"""M3b: onboarding personas end to end: call -> validator -> (fake) Tenent /onboard or /lead-status."""
import asyncio
from dataclasses import dataclass
from datetime import datetime

from app.integrations.fake_tenent import FakeTenent
from app.integrations.tenent_client import TenentClient
from app.runner.onboarding import run_onboarding
from app.runner.policy import IST
from app.store import JsonStore
from app.transports.base import ScriptedOwner
from tests.fakes import FakeLLM

SECRET = "k" * 64
NOW = datetime(2026, 12, 10, 11, 30, tzinfo=IST)
PHONE = "+919811112222"


@dataclass
class S:
    caller_pepper: str = "pepper"
    default_max_beds_per_variant: int = 25


def lead(lang="en-IN"):
    return {"lead_id": "ChIJtest", "place_id": "ChIJtest", "city_slug": "hyderabad", "area_slug": "kphb",
            "area_name": "KPHB", "gender_guess": "boys", "language_guess": lang}


def call(lines, lang="en-IN", tmp_path=None, name="Sri Sai Boys PG", store=None, now=NOW):
    tenent = FakeTenent(SECRET, leads=[{**lead(lang), "_phone": PHONE}])
    client = TenentClient("https://tenent.test", SECRET, client=tenent.client(), backoff=0)
    store = store or JsonStore(tmp_path / "store.json")
    owner = ScriptedOwner(lines)
    res = asyncio.run(run_onboarding(lead(lang), owner=owner, llm=FakeLLM(), tenent=client, store=store, settings=S(),
                                     phone_override=PHONE, display_name_override=name, now=now))
    return res, tenent, store, owner


HAPPY_EN = [
    "yes, who is this?", "I am the owner", "ok sure, go ahead", "boys",
    "we have 2 sharing and 3 sharing",
    "7500", "20 beds", "3 are free",
    "6000 per month", "thirty", "full",
    "yes we give food", "breakfast and dinner", "both veg and non veg",
    "wifi, hot water, washing machine and cctv, no AC",
    "5000", "10:30 at night", "near JNTU metro, KPHB 6th phase", "my name is Ramesh",
    "yes correct", "yes", "yes please", "ok",
]


def test_1_owner_happy_path_creates_pending_listing(tmp_path):
    res, tenent, store, owner = call(HAPPY_EN, tmp_path=tmp_path)
    assert res["decision"] == "onboarded", (res, owner.heard[-3:])
    assert res["claim_url"].startswith("https://t.me/TenentPartnerBot?start=claim_")
    created = tenent.created[res["listing_id"]]
    assert created["status"] == "pending"
    assert created["rooms"] == [{"label": "2 Sharing", "price": 7500, "total_beds": 20, "free_beds": 3},
                                {"label": "3 Sharing", "price": 6000, "total_beds": 30, "free_beds": 0}]
    assert created["gender"] == "Boys" and created["owner_name"] == "Ramesh"
    assert created["food"] == {"available": True, "meals": ["Breakfast", "Dinner"], "type": ["Veg", "Non-Veg"]}
    assert created["amenities"] == ["wifi", "hot_water", "washing_machine", "cctv"]
    assert created["cost"] == {"deposit": 5000} and created["rules"] == {"entry_time": "10:30 PM"}
    assert created["consent"]["listing"] and created["consent"]["refresh_calls"] and created["consent"]["whatsapp_sms"]
    turn = created["consent"]["evidence"]["transcript_turn"]
    log = store._load()["onboarding_call_logs"][0]
    assert log["transcript"][turn]["role"] == "owner" and log["transcript"][turn]["text"] == "yes"
    assert created["validation_report"]["passed"] is True
    assert "automated" in owner.heard[0] and "recorded" in owner.heard[0]  # disclosed in the first sentence
    assert "7500" in owner.heard[-5] and "30 beds, full" in owner.heard[-5]  # every number read back
    assert PHONE not in str(store._load())  # the number is never stored


def test_2_manager_can_list_the_pg(tmp_path):
    lines = list(HAPPY_EN)
    lines[1] = "I'm not the owner, I am the manager"
    res, tenent, _, _ = call(lines, tmp_path=tmp_path)
    assert res["decision"] == "onboarded"
    assert tenent.created[res["listing_id"]]["role"] == "manager"


def test_3_already_on_tenent(tmp_path):
    res, tenent, _, _ = call(["yes", "we are already listed on Tenent"], tmp_path=tmp_path)
    assert res["decision"] == "already_listed" and tenent.leads["ChIJtest"]["status"] == "already_listed"
    assert not tenent.created


def test_4_declines(tmp_path):
    res, tenent, _, _ = call(["yes", "owner", "no thanks, not interested"], tmp_path=tmp_path)
    assert res["decision"] == "declined" and tenent.leads["ChIJtest"]["status"] == "declined"


def test_5_opt_out_blocks_future_calls(tmp_path):
    res, tenent, store, _ = call(["yes", "don't call this number again"], tmp_path=tmp_path)
    assert res["decision"] == "opted_out" and tenent.leads["ChIJtest"]["status"] == "opted_out"
    assert store.is_opted_out(PHONE)
    again, *_ = call(["yes"], tmp_path=tmp_path, store=store, now=datetime(2026, 12, 12, 11, 0, tzinfo=IST))
    assert again["decision"] == "skipped" and again["reason"] == "opted_out"


def test_6_wrong_number(tmp_path):
    res, tenent, _, _ = call(["no, wrong number"], tmp_path=tmp_path)
    assert res["decision"] == "wrong_number" and tenent.leads["ChIJtest"]["status"] == "wrong_number"


def test_7_gives_a_different_owner_number(tmp_path):
    res, tenent, _, owner = call(["yes", "no, I am the cook", "98480 22338", "yes"], tmp_path=tmp_path)
    assert res["decision"] == "not_owner"
    upd = tenent.lead_updates[-1]
    assert upd["status"] == "not_owner" and upd["referred_phone"] == "+919848022338"
    assert "98480 22338" in owner.heard[3]  # the number was read back before it was accepted


def test_8_price_nonsense_is_questioned_then_fixed(tmp_path):
    lines = list(HAPPY_EN)
    lines[5:6] = ["75", "no, seven thousand five hundred"]
    res, tenent, _, owner = call(lines, tmp_path=tmp_path)
    assert any("75 rupees" in h for h in owner.heard)
    assert res["decision"] == "onboarded"
    assert tenent.created[res["listing_id"]]["rooms"][0]["price"] == 7500


def test_8b_insisted_price_nonsense_is_flagged_for_admin(tmp_path):
    lines = list(HAPPY_EN)
    lines[5:6] = ["75", "yes 75"]
    res, tenent, _, _ = call(lines, tmp_path=tmp_path)
    assert res["decision"] == "flagged_for_review"
    created = tenent.created[res["listing_id"]]
    assert created["validation_report"]["passed"] is False
    assert any(f.startswith("price_out_of_band:2 Sharing") for f in created["validation_report"]["flags"])
    assert any(f.startswith("price_order") for f in created["validation_report"]["flags"])


def test_readback_correction_reasks_only_that_room(tmp_path):
    lines = HAPPY_EN[:19] + ["no, 3 sharing is wrong", "6500", "30", "2", "yes correct", "yes", "yes", "yes"]
    res, tenent, _, owner = call(lines, tmp_path=tmp_path)
    assert res["decision"] == "onboarded", owner.heard[-6:]
    assert tenent.created[res["listing_id"]]["rooms"][1] == {"label": "3 Sharing", "price": 6500, "total_beds": 30,
                                                             "free_beds": 2}


def test_no_listing_consent_creates_nothing(tmp_path):
    lines = HAPPY_EN[:20] + ["no, don't list it"]
    res, tenent, _, _ = call(lines, tmp_path=tmp_path)
    assert res["decision"] == "declined" and not tenent.created


def test_telugu_onboarding(tmp_path):
    lines = ["అవును", "నేను ఓనర్ ని", "సరే చెప్పండి", "బాయ్స్", "టూ షేరింగ్ మరియు త్రీ షేరింగ్",
             "ఏడున్నర వేలు", "ఇరవై బెడ్లు", "మూడు ఖాళీ", "ఆరు వేలు", "ముప్పై", "ఫుల్",
             "అవును భోజనం ఉంది", "టిఫిన్ మరియు డిన్నర్", "వెజ్ మరియు నాన్ వెజ్", "వైఫై, హాట్ వాటర్, ఏసీ లేదు",
             "ఐదు వేలు", "పదిన్నర", "జేఎన్టీయూ మెట్రో దగ్గర", "నా పేరు రమేష్", "అవును కరెక్ట్", "అవును", "అవును", "సరే"]
    res, tenent, _, owner = call(lines, lang="te-IN", tmp_path=tmp_path)
    assert res["decision"] == "onboarded", owner.heard[-3:]
    c = tenent.created[res["listing_id"]]
    assert c["rooms"][0]["price"] == 7500 and c["rooms"][1]["free_beds"] == 0 and c["owner_name"] == "రమేష్"
    assert c["amenities"] == ["wifi", "hot_water"] and c["rules"]["entry_time"] == "10:30 PM"


def test_hindi_onboarding(tmp_path):
    lines = ["हाँ जी", "मैं मालिक हूँ", "ठीक है", "लड़कों के लिए", "दो शेयरिंग और तीन शेयरिंग",
             "साढ़े सात हज़ार", "बीस", "तीन", "छह हज़ार", "तीस", "फुल",
             "हाँ खाना देते हैं", "नाश्ता और डिनर", "सिर्फ वेज", "वाईफाई और गर्म पानी",
             "पांच हज़ार", "साढ़े दस बजे", "जेएनटीयू मेट्रो के पास", "मेरा नाम रमेश है", "हाँ सही है", "हाँ", "हाँ", "हाँ"]
    res, tenent, _, owner = call(lines, lang="hi-IN", tmp_path=tmp_path)
    assert res["decision"] == "onboarded", owner.heard[-3:]
    c = tenent.created[res["listing_id"]]
    assert c["rooms"][0]["price"] == 7500 and c["food"]["type"] == ["Veg"] and c["owner_name"] == "रमेश"


def test_owner_answering_disclose_with_role_skips_the_role_question(tmp_path):
    lines = ["నేను ఉనర్ని."] + ["సరే చెప్పండి"]
    res, tenent, store, owner = call(lines + ["బాయ్స్"], lang="te-IN", tmp_path=tmp_path)
    assert "ఓనర్ గారా" not in " ".join(owner.heard)  # role was never asked
    assert "బాయ్స్ పీజీనా" in owner.heard[2]  # straight to permission, then gender


def test_llm_guess_alone_never_ends_the_call_as_wrong_number(tmp_path):
    class NoSayer(FakeLLM):
        async def chat_json(self, messages, **kw):
            parsed, res = await super().chat_json(messages, **kw)
            return ({**parsed, "intent": "no"} if "listening module" in messages[0]["content"] else parsed), res
    tenent = FakeTenent(SECRET, leads=[lead()])
    client = TenentClient("https://tenent.test", SECRET, client=tenent.client(), backoff=0)
    res = asyncio.run(run_onboarding(lead(), owner=ScriptedOwner(["mmm hmm?", "yes"]), llm=NoSayer(), tenent=client,
                                     store=JsonStore(tmp_path / "s.json"), settings=S(), phone_override=PHONE,
                                     display_name_override="X PG", now=NOW))
    assert res["decision"] != "wrong_number"
