"""M2b: the 8 refresh personas, run end to end through the runner:
policy -> call -> 4-layer validator -> (fake) Tenent endpoints / review queue / store."""
import asyncio
from dataclasses import dataclass
from datetime import datetime

import pytest

from app.integrations.fake_tenent import FakeTenent
from app.integrations.tenent_client import TenentClient
from app.runner.policy import IST
from app.runner.refresh import run_refresh
from app.store import JsonStore
from app.transports.base import ScriptedOwner
from tests.fakes import FakeLLM

SECRET = "s" * 64
IN_WINDOW = datetime(2026, 12, 10, 11, 0, tzinfo=IST)  # Thursday 11:00 IST


@dataclass
class S:
    caller_pepper: str = "pepper"
    default_max_beds_per_variant: int = 25


def item(lang="en-IN", v1=(3, 10), v2=(1, 12), phone="+919800000001", lid="L1"):
    return {"listing_id": lid, "owner_id": "O1", "phone_e164": phone, "owner_name": "Ramesh",
            "title": "Sri Sai PG", "language_pref": lang, "last_confirmed_at": "2026-11-20",
            "variants": [{"variant_id": "v1", "label": "2 Sharing AC", "price": 7500, "stock_count": v1[0], "total_beds": v1[1]},
                         {"variant_id": "v2", "label": "3 Sharing Non-AC", "price": 6000, "stock_count": v2[0], "total_beds": v2[1]}]}


def call(lines, it=None, llm=None, picks_up=True, tmp_path=None, now=IN_WINDOW):
    it = it or item()
    tenent = FakeTenent(SECRET, listings=[it])
    client = TenentClient("https://tenent.test", SECRET, client=tenent.client(), backoff=0)
    store = JsonStore(tmp_path / "store.json")
    llm = llm or FakeLLM()
    res = asyncio.run(run_refresh(it, owner=ScriptedOwner(lines, picks_up), llm=llm, tenent=client,
                                  store=store, settings=S(), now=now))
    return res, tenent, store


def test_1_happy_english_auto_updates(tmp_path):
    res, tenent, store = call(["yes, go ahead", "two sharing has 2 beds free and three sharing is full",
                               "yes correct"], tmp_path=tmp_path)
    assert res["decision"] == "auto_updated", res
    assert tenent.stock_writes[0]["variants"] == [{"variant_id": "v1", "stock_count": 2}, {"variant_id": "v2", "stock_count": 0}]
    assert tenent.stock_writes[0]["confirm"] is True
    assert tenent.listings["L1"]["last_confirmed_at"] == "now"
    log = store._load()["call_logs"][0]
    assert log["decision"] == "auto_updated" and log["validation_report"]["passed"]
    assert "+91" not in str(store._load())  # no raw phone anywhere in logs/jobs


def test_2_tenglish_auto_updates(tmp_path):
    res, tenent, _ = call(["haan cheppandi", "2 sharing lo rendu beds unnayi, 3 sharing full ayipoyindi",
                           "avunu correct"], item(lang="te-IN"), tmp_path=tmp_path)
    assert res["decision"] == "auto_updated", res
    assert res["counts"] == {"v1": 2, "v2": 0}


def test_3_absurd_500_beds_goes_to_review(tmp_path):
    res, tenent, store = call(["yes", "two sharing 500 beds, three sharing 1 bed", "yes"], tmp_path=tmp_path)
    assert res["decision"] == "flagged_for_review"
    assert any(f.startswith("exceeds_max_capacity:v1") for f in res["flags"])
    assert not tenent.stock_writes and tenent.reviews[0]["listing_id"] == "L1"
    assert store._load()["reviews"][0]["proposed_changes"]["v1"]["reported"] == 500


def test_4_driving_schedules_callback_without_writing(tmp_path):
    res, tenent, store = call(["sorry I'm driving, call me after 6 pm"], tmp_path=tmp_path)
    assert res["decision"] == "callback_requested" and not tenent.stock_writes
    assert res["next_attempt_at"].startswith("2026-12-10T18:00")
    assert store._load()["refresh_jobs"].popitem()[1]["status"] == "retry_scheduled"


def test_5_mid_call_correction_uses_corrected_numbers(tmp_path):
    res, tenent, _ = call(["हाँ", "दो शेयरिंग में एक, तीन शेयरिंग में तीन", "नहीं, तीन शेयरिंग में दो", "हाँ सही है"],
                          item(lang="hi-IN"), tmp_path=tmp_path)
    assert res["decision"] == "auto_updated", res
    assert tenent.stock_writes[0]["variants"] == [{"variant_id": "v1", "stock_count": 1}, {"variant_id": "v2", "stock_count": 2}]


def test_6_drop_before_readback_changes_nothing(tmp_path):
    res, tenent, store = call(["yes", "two sharing has 4 beds"], tmp_path=tmp_path)  # then the line drops
    assert res["status"] == "dropped" and res["decision"] == "rejected_no_change"
    assert not tenent.stock_writes and not tenent.reviews and res["next_attempt_at"]


def test_7_jump_1_to_18_goes_to_review(tmp_path):
    res, tenent, _ = call(["yes", "two sharing 18 beds free, three sharing full", "yes correct"],
                          item(v1=(1, 20)), tmp_path=tmp_path)
    assert res["decision"] == "flagged_for_review"
    assert "suspicious_jump:v1:1->18" in res["flags"] and not tenent.stock_writes


def test_8_opt_out_is_honoured_at_once_and_blocks_next_call(tmp_path):
    res, tenent, store = call(["please don't call me again"], tmp_path=tmp_path)
    assert res["decision"] == "opted_out" and tenent.opt_outs[0]["phone_e164"] == "+919800000001"
    assert store.is_opted_out("+919800000001")
    again = asyncio.run(run_refresh(item(), owner=ScriptedOwner(["yes"]), llm=FakeLLM(), tenent=None,
                                    store=store, settings=S(), now=IN_WINDOW))
    assert again == {"decision": "skipped", "reason": "opted_out", "listing_id": "L1"}


# ---- extra guarantees ---------------------------------------------------------

def test_auditor_down_means_review_not_auto_update(tmp_path):
    res, tenent, _ = call(["yes", "two sharing 2 free, three sharing full", "yes"], llm=FakeLLM(fail_auditor=True),
                          tmp_path=tmp_path)
    assert res["decision"] == "flagged_for_review" and "auditor_unavailable" in res["flags"]


class DeadLLM:
    async def chat_json(self, messages, **kw):
        from app.core.llm_router import LLMError
        raise LLMError(["all providers down"])


def test_rules_still_work_when_every_llm_is_down(tmp_path):
    res, tenent, _ = call(["yes", "two sharing has 2 beds free, three sharing is full", "yes correct"],
                          llm=DeadLLM(), tmp_path=tmp_path)
    assert res["counts"] == {"v1": 2, "v2": 0} and res["status"] == "confirmed"
    # but nothing goes live unaudited
    assert res["decision"] == "flagged_for_review" and "auditor_unavailable" in res["flags"]
    assert not tenent.stock_writes


def test_no_answer_retries_once_after_24h_then_stops(tmp_path):
    res, _, store = call([], picks_up=False, tmp_path=tmp_path)
    assert res["decision"] == "no_answer" and res["next_attempt_at"].startswith("2026-12-11T11:00")
    it = item()
    res2 = asyncio.run(run_refresh(it, owner=ScriptedOwner([], False), llm=FakeLLM(), tenent=None, store=store,
                                   settings=S(), now=datetime(2026, 12, 11, 11, 0, tzinfo=IST)))
    assert res2["decision"] == "no_answer" and res2["next_attempt_at"] is None


@pytest.mark.parametrize("when,reason", [
    (datetime(2026, 12, 13, 11, 0, tzinfo=IST), "outside_call_window"),   # Sunday
    (datetime(2026, 12, 10, 19, 45, tzinfo=IST), "outside_call_window"),  # after 19:30
    (datetime(2027, 1, 26, 11, 0, tzinfo=IST), "outside_call_window"),    # Republic Day
])
def test_never_calls_outside_window(tmp_path, when, reason):
    res, _, _ = call(["yes"], tmp_path=tmp_path, now=when)
    assert res["decision"] == "skipped" and res["reason"] == reason
