"""Conversation engine tests with a fake LLM that never extracts anything,
so these prove the deterministic layer + state machine on their own."""
import asyncio

from app.core.conversation import CallContext, CallSession, Variant
from app.core.llm_router import LLMResult

VARIANTS = [Variant("v1", "2 Sharing AC", 3, 10), Variant("v2", "3 Sharing Non-AC", 1, 12)]


class UselessLLM:
    calls = 0

    async def chat_json(self, messages, **kw):
        UselessLLM.calls += 1
        return {"intent": "unclear", "counts": {}}, LLMResult("{}", "fake", "fake", 1)


def run(lang, lines):
    s = CallSession(CallContext("l1", "Hostel", "Owner", lang, VARIANTS), UselessLLM())
    said = [s.opening()]
    for line in lines:
        if s.done:
            break
        said.append(asyncio.run(s.handle(line)))
    return s, said


def test_telugu_happy_path_needs_readback_yes():
    s, said = run("te-IN", ["అవును చెప్పండి", "టూ షేరింగ్ లో రెండు బెడ్లు, త్రీ షేరింగ్ ఫుల్", "అవును కరెక్ట్"])
    assert s.outcome.status == "confirmed" and s.outcome.counts == {"v1": 2, "v2": 0}
    assert "కన్ఫర్మ్" in said[2]  # read back before accepting


def test_no_confirmation_means_no_counts():
    s, _ = run("en-IN", ["yes", "two sharing has 4 beds, three sharing is full"])
    assert s.outcome.status == "in_progress" and s.outcome.counts == {} and not s.outcome.readback_confirmed


def test_hindi_correction_during_readback():
    s, said = run("hi-IN", ["हाँ", "दो शेयरिंग में एक, तीन शेयरिंग में तीन", "नहीं, तीन शेयरिंग में दो", "हाँ सही है"])
    assert s.outcome.counts == {"v1": 1, "v2": 2}
    assert "2 बेड खाली" in said[3]


def test_asks_for_missing_room():
    s, said = run("en-IN", ["yes", "two sharing has four beds free", "three sharing is full", "yes"])
    assert "3 Sharing Non-AC" in said[2] and "2 Sharing AC" not in said[2]
    assert s.outcome.counts == {"v1": 4, "v2": 0}


def test_opt_out_and_busy_end_the_call_without_llm():
    UselessLLM.calls = 0
    s, _ = run("te-IN", ["దయచేసి ఇకపై కాల్ చేయకండి"])
    assert s.outcome.status == "opted_out" and s.done
    s, _ = run("hi-IN", ["अभी बिज़ी हूँ, बाद में कॉल करो"])
    assert s.outcome.status == "callback"
    assert UselessLLM.calls == 0


def test_gives_up_after_repeated_unclear_answers():
    s, _ = run("en-IN", ["yes", "hmm", "what", "uh"])
    assert s.outcome.status == "unconfirmed" and s.done and s.outcome.counts == {}
