"""Tenent client (HMAC, retries, idempotency), Places lookup (cap, no storage), privacy, policy, new parsers."""
import asyncio
import hashlib
import hmac
import json
from datetime import datetime

import httpx
import pytest

from app.core.numbers import amounts, normalize_numbers, parse_amount, parse_phone_in, parse_time
from app.integrations.fake_tenent import FakeTenent
from app.integrations.places import PlacesLookup, PlacesQuotaExceeded
from app.integrations.tenent_client import TenentClient, TenentError, canonical, sign, verify
from app.privacy import mask, phone_hash, to_e164
from app.runner.policy import IST, callback_time_from_text, in_window, into_window, next_retry


# ---- HMAC contract -----------------------------------------------------------
def test_signature_matches_the_documented_formula():
    body = b'{"a":1}'
    expected = hmac.new(b"secret", b"1700000000\nPOST\n/api/internal/caller/stock\n" + body, hashlib.sha256).hexdigest()
    assert sign("secret", "1700000000", "post", "/api/internal/caller/stock", body) == expected
    # documented test vector (docs/TENENT-CONTRACT.md)
    assert sign("test-secret", "1700000000", "GET", "/api/internal/caller/due-refresh?limit=50", b"") == \
        "facaa92133c8bc8dcac4d1f2cd5574fccdc5c9df6201d50e85e370431ed7049c"
    assert sign("test-secret", "1700000000", "POST", "/api/internal/caller/stock",
                b'{"idempotency_key":"k1","listing_id":"L1"}') == \
        "1b52f2cc341d5198bd0df5bf871f53ee228680ebf831f33a2ccecef1473085c6"
    assert canonical("1", "get", "/p", b"") == b"1\nGET\n/p\n"


def test_verify_rejects_stale_and_tampered_requests():
    sig = sign("s", "1000", "POST", "/x", b"{}")
    assert verify("s", "1000", sig, "POST", "/x", b"{}", now=1100)
    assert not verify("s", "1000", sig, "POST", "/x", b"{}", now=1000 + 301)  # clock skew > 300 s
    assert not verify("s", "1000", sig, "POST", "/x", b'{"a":1}', now=1100)  # body changed
    assert not verify("other", "1000", sig, "POST", "/x", b"{}", now=1100)


def test_client_signs_every_request_and_wrong_secret_is_rejected():
    tenent = FakeTenent("right" * 13)
    good = TenentClient("https://tenent.test", "right" * 13, client=tenent.client(), backoff=0)
    assert asyncio.run(good.amenities())[0]["key"] == "ac"
    bad = TenentClient("https://tenent.test", "wrong" * 13, client=tenent.client(), backoff=0)
    with pytest.raises(TenentError) as e:
        asyncio.run(bad.due_refresh(limit=5))
    assert e.value.status == 401 and tenent.rejected == ["/api/internal/caller/due-refresh?limit=5"]


def test_retries_5xx_but_not_4xx_and_idempotency_applies_once():
    calls = {"n": 0}
    tenent = FakeTenent("s" * 64, listings=[{"listing_id": "L", "variants": [{"variant_id": "v", "stock_count": 0}]}])

    def flaky(request):
        calls["n"] += 1
        if calls["n"] <= 2:
            return httpx.Response(503, text="busy")
        return tenent.handle(request)

    client = TenentClient("https://tenent.test", "s" * 64, backoff=0,
                          client=httpx.AsyncClient(transport=httpx.MockTransport(flaky)))
    args = dict(idempotency_key="log-1", listing_id="L", call_log_id="log-1",
                variants=[{"variant_id": "v", "stock_count": 3}])
    assert asyncio.run(client.post_stock(**args))["ok"]
    assert calls["n"] == 3
    asyncio.run(client.post_stock(**args))  # retried by a later run: applied once
    assert len(tenent.stock_writes) == 1 and tenent.alerts_fired == ["v"]

    def four_oh_four(request):
        calls["n"] += 1
        return httpx.Response(404, text="nope")
    calls["n"] = 0
    c2 = TenentClient("https://tenent.test", "s" * 64, backoff=0,
                      client=httpx.AsyncClient(transport=httpx.MockTransport(four_oh_four)))
    with pytest.raises(TenentError):
        asyncio.run(c2.due_onboarding())
    assert calls["n"] == 1


# ---- Places ------------------------------------------------------------------
def test_places_lookup_uses_enterprise_field_mask_and_daily_cap(tmp_path):
    seen = []

    def google(request):
        seen.append(request)
        return httpx.Response(200, json={"displayName": {"text": "Sri Sai PG"},
                                         "internationalPhoneNumber": "+91 98480 22338"})

    p = PlacesLookup("key", daily_cap=2, usage_file=tmp_path / "u.json",
                     client=httpx.AsyncClient(transport=httpx.MockTransport(google)))
    c = asyncio.run(p.contact("ChIJabc"))
    assert c.phone_e164 == "+919848022338" and c.display_name == "Sri Sai PG"
    assert "98480" not in repr(c)
    assert seen[0].headers["X-Goog-FieldMask"] == "nationalPhoneNumber,internationalPhoneNumber,displayName"
    assert str(seen[0].url) == "https://places.googleapis.com/v1/places/ChIJabc"
    asyncio.run(p.contact("ChIJabc"))
    with pytest.raises(PlacesQuotaExceeded):
        asyncio.run(p.contact("ChIJabc"))
    assert "98480" not in (tmp_path / "u.json").read_text()


# ---- privacy -----------------------------------------------------------------
def test_phone_normalisation_and_hash():
    assert to_e164("098480 22338") == to_e164("+91 98480-22338") == to_e164("9848022338") == "+919848022338"
    assert to_e164("12345") is None
    h = phone_hash("+919848022338", "pep")
    assert len(h) == 64 and "9848022338" not in h and h != phone_hash("+919848022338", "other")
    assert mask("+919848022338") == "+91******2338"
    with pytest.raises(ValueError):
        phone_hash("+919848022338", "")


# ---- policy ------------------------------------------------------------------
def test_call_window():
    assert in_window(datetime(2026, 12, 10, 10, 0, tzinfo=IST))
    assert not in_window(datetime(2026, 12, 10, 9, 59, tzinfo=IST))
    assert not in_window(datetime(2026, 12, 10, 19, 30, tzinfo=IST))
    assert not in_window(datetime(2026, 12, 13, 12, 0, tzinfo=IST))  # Sunday
    assert not in_window(datetime(2026, 8, 15, 12, 0, tzinfo=IST), extra=set())
    # Saturday 19:45 -> Monday 10:00
    assert into_window(datetime(2026, 12, 12, 19, 45, tzinfo=IST), extra=set()) == datetime(2026, 12, 14, 10, 0, tzinfo=IST)


def test_retry_rules():
    now = datetime(2026, 12, 10, 11, 0, tzinfo=IST)
    assert next_retry("no_answer", 1, now, extra=set()) == datetime(2026, 12, 11, 11, 0, tzinfo=IST)
    assert next_retry("no_answer", 2, now, extra=set()) is None
    assert callback_time_from_text("call after 6 pm", now) == datetime(2026, 12, 10, 18, 0, tzinfo=IST)
    late = callback_time_from_text("call at 8 pm", now)  # 20:00 is outside the window -> next morning
    assert next_retry("callback", 1, now, late, extra=set()) == datetime(2026, 12, 11, 10, 0, tzinfo=IST)


# ---- parsers -----------------------------------------------------------------
@pytest.mark.parametrize("text,lang,amount", [
    ("seven thousand five hundred", "en", 7500), ("7.5k", "en", 7500), ("rent is 7,500", "en", 7500),
    ("ఏడున్నర వేలు", "te", 7500), ("ఆరు వేల ఐదు వందలు", "te", 6500), ("साढ़े सात हज़ार", "hi", 7500),
    ("छह हज़ार पांच सौ", "hi", 6500), ("one lakh", "en", 100000), ("2 sharing 7500", "en", 7500),
])
def test_amounts(text, lang, amount):
    assert parse_amount(normalize_numbers(text, lang)) == amount


@pytest.mark.parametrize("text,lang,expected", [
    ("10:30", "en", "10:30 PM"), ("10 30", "en", "10:30 PM"), ("పదిన్నర", "te", "10:30 PM"),
    ("పది గంటల ముప్పై", "te", "10:30 PM"), ("साढ़े दस बजे", "hi", "10:30 PM"), ("9 pm", "en", "9:00 PM"),
    ("no restriction, 24 hours", "en", "No restriction"), ("12", "en", "12:00 AM"),
])
def test_gate_time(text, lang, expected):
    assert parse_time(normalize_numbers(text, lang)) == expected


def test_misc_numbers():
    assert normalize_numbers("twenty five", "en") == "25"
    assert amounts(normalize_numbers("2 sharing lo 20 3 sharing lo 30", "te")) == [2, 20, 3, 30]  # no 23
    assert normalize_numbers("తూ షేరింగ్ లో రెండు", "te").startswith("2 షేరింగ్")
    assert parse_phone_in(normalize_numbers("nine eight four eight zero two two three three eight", "en")) == "+919848022338"
    assert json.dumps(normalize_numbers("బీస్", "te"))  # unknown words pass through untouched


def test_fuzzy_yes_no_only_for_short_indic_replies():
    from app.core.numbers import fuzzy_yes_no
    assert fuzzy_yes_no("అవునండీ") == "yes"         # Whisper spelling of అవునండి
    assert fuzzy_yes_no("Sri Sai PG") is None        # Latin words are never fuzzed
    assert fuzzy_yes_no("మా దగ్గర రెండు షేరింగ్ రూమ్స్ ఉన్నాయి సార్") is None  # long replies are not yes/no


def test_whisper_spellings_seen_on_real_audio():
    from app.core.numbers import detect_intent_keywords, rule_extract
    n = normalize_numbers("2 శేరిం లో రిండు బేడ్లు, 3 శేరిం ఫుల.", "te")
    assert rule_extract(n, [("v1", "2 Sharing AC"), ("v2", "3 Sharing Non-AC")]) == {"v1": 2, "v2": 0}
    for heard in ("ఆను.", "అవను కరెక్ట", "हाजी", "TK"):
        assert detect_intent_keywords(heard) == "yes", heard


def test_invented_speech_to_text_is_discarded():
    from app.core.stt_router import looks_hallucinated
    assert looks_hallucinated("ఉు కం ఠజలు బియరు వారారా  ністр吊ు గరారాను", "te-IN")  # Cyrillic + CJK in Telugu
    assert not looks_hallucinated("2 షేరింగ్ లో రెండు బెడ్లు ఖాళిగా ఉన్నాయి?", "te-IN")
    assert not looks_hallucinated("साढ़े सात हज़ार।", "hi-IN")
    assert looks_hallucinated("word " * 50, "en-IN")


def test_hindi_whisper_number_spellings():
    assert parse_amount(normalize_numbers("साढ़े साथ हजार", "hi")) == 7500
    assert parse_amount(normalize_numbers("चेह हजाएं", "hi")) == 6000
    assert normalize_numbers("बीस्ट", "hi") == "20" and normalize_numbers("फूँ", "hi") == "0 (full)"
    assert normalize_numbers("मेरे साथ रहते हैं", "hi") == "मेरे साथ रहते हैं"  # "with" stays "with"


def test_scripted_owner_repeats_only_when_asked_again():
    from app.transports.base import ScriptedOwner
    o = ScriptedOwner(["a", "b"], repeat_on_sorry=True)
    assert asyncio.run(o.reply("Question?")) == "a"
    assert asyncio.run(o.reply("Sorry, I didn't catch that. Question?")) == "a"
    assert asyncio.run(o.reply("Next?")) == "b"


def test_telugu_whisper_spellings_from_voice_runs():
    from app.core import lexicon as lx
    assert lx.room_types(normalize_numbers("తు శేరింగ్, మరయు త్రి శేరింగ్.", "te")) == [2, 3]
    assert parse_amount(normalize_numbers("ఏడు నరవేలు", "te")) == 7500
    assert parse_amount(normalize_numbers("ఆరు వేళు", "te")) == 6000
    assert parse_time(normalize_numbers("పదినారా.", "te")) == "10:30 PM"
    assert normalize_numbers("ఫూల", "te") == "0 (full)" and normalize_numbers("ముపి", "te") == "30"
    assert lx.food_types_of("విజ మరయు నాన విజ") == ["Veg", "Non-Veg"]
    assert lx.amenities_of("విపాయ్, హాట్ వాటర్, ఏసీ లేదు.", ["ac", "wifi", "hot_water"]) == (["wifi", "hot_water"], ["ac"])


def test_prompt_echo_is_discarded_but_real_answers_are_not():
    from app.core.stt_router import echoes_prompt
    q = "3 शेयरिंग का एक व्यक्ति का महीने का किराया कितना है?"
    assert echoes_prompt("कि शेयरिंगे कि शेयरिंगे जारी शेयरिंगी का महीने कितना है?", q)
    assert not echoes_prompt("छह हज़ार", q)
    assert not echoes_prompt("2 షేరింగ్ లో రెండు బెడ్లు ఖాళిగా ఉన్నాయి?",
                             "ప్రస్తుతం 2 షేరింగ్ ఏసీ మరియు 3 షేరింగ్ నాన్ ఏసీ లో ఎన్ని బెడ్లు ఖాళీగా ఉన్నాయి?")


def test_second_miss_on_a_number_asks_for_english_digits():
    from app.core.onboarding import OnboardingContext, OnboardingSession
    from tests.fakes import FakeLLM
    s = OnboardingSession(OnboardingContext("L", "hi-IN", pg_name="X"), FakeLLM())
    s.opening()
    for line in ["हाँ", "मैं मालिक हूँ", "ठीक है", "लड़कों के लिए", "दो शेयरिंग", "साढ़े सात हज़ार"]:
        asyncio.run(s.handle(line))
    first = asyncio.run(s.handle("इस"))
    second = asyncio.run(s.handle("इस"))
    assert first.startswith("माफ़ कीजिए, ठीक से") and "अंग्रेज़ी" in second
    assert "कुल" in asyncio.run(s.handle("thirty")) or s.data.rooms[0].total_beds == 30


def test_repeated_amount_is_not_added_up():
    assert amounts(normalize_numbers("seven thousand five hundred, seven thousand five hundred", "en")) == [7500, 7500]
    assert amounts(normalize_numbers("7.5 వేలు [said: ఏడున్నర వేలు]", "te")) == [7500, 7500]
    assert amounts(normalize_numbers("one lakh twenty thousand", "en")) == [120000]


def test_auditor_recheck_clears_false_alarm_but_not_a_wrong_number():
    from app.core.llm_router import LLMResult
    from app.core.validator import _audit

    class Picky:
        def __init__(self, recheck_number):
            self.n = recheck_number

        async def chat_json(self, messages, **kw):
            if messages[0]["content"].startswith("You audit"):
                return ({"items": [{"item": "3 Sharing: 0 beds free (full)", "matches": False}], "confidence": 0.9},
                        LLMResult("{}", "p", "m", 1))
            return {"owner_number": self.n, "statement_true": True}, LLMResult("{}", "p", "m", 1)

    tr = [{"role": "owner", "text": "full"}]
    ok, info = asyncio.run(_audit(Picky(0), tr, "- 3 Sharing: 0 beds free (full)", None))
    assert ok >= 0.85 and info["cleared_on_recheck"]
    bad, _ = asyncio.run(_audit(Picky(4), tr, "- 3 Sharing: 0 beds free (full)", None))
    assert bad == 0.3  # the recheck quoted a different number: still a mismatch
