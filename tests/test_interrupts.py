"""Owners who don't just answer: questions back, small talk, 'wait', language switch,
'we sold the hostel', abuse. Offline (an LLM that never understands anything), so these
prove the rules on their own."""
import asyncio

import pytest

from app.core.conversation import CallContext, CallSession, Variant
from app.core.interrupts import detect, wanted_language
from app.core.llm_router import LLMResult
from app.core.onboarding import OnboardingContext, OnboardingSession

VARIANTS = [Variant("v1", "2 Sharing AC", 3, 10), Variant("v2", "3 Sharing Non-AC", 1, 12)]


class NoLLM:
    async def chat_json(self, messages, **kw):
        return {"intent": "unclear", "counts": {}, "value": None}, LLMResult("{}", "fake", "fake", 1)


def refresh(lang, lines):
    s = CallSession(CallContext("l1", "Sri Sai Hostel", "Ramesh", lang, list(VARIANTS)), NoLLM())
    said = [s.opening()]
    for line in lines:
        if s.done:
            break
        said.append(asyncio.run(s.handle(line)))
    return s, said


def onboarding(lang, lines):
    s = OnboardingSession(OnboardingContext(lead_id="x", language=lang, pg_name="Sri Sai PG"), NoLLM())
    said = [s.opening()]
    for line in lines:
        if s.done:
            break
        said.append(asyncio.run(s.handle(line)))
    return s, said


@pytest.mark.parametrize("text,lang,kind", [
    ("Yes, who is this?", "en-IN", "who"), ("మీరు ఎవరు?", "te-IN", "who"), ("आप कौन बोल रहे हैं?", "hi-IN", "who"),
    ("are you a robot?", "en-IN", "robot"), ("మీరు రోబోనా?", "te-IN", "robot"),
    ("how did you get my number", "en-IN", "source"), ("నా నంబర్ ఎక్కడ దొరికింది?", "te-IN", "source"),
    ("is it free?", "en-IN", "cost"), ("is this a scam?", "en-IN", "scam"),
    ("why are you calling?", "en-IN", "purpose"), ("ఎంత సేపు పడుతుంది?", "te-IN", "duration"),
    ("what?", "en-IN", "repeat"), ("హలో?", "te-IN", "repeat"), ("మళ్ళీ చెప్పండి", "te-IN", "repeat"),
    ("one minute", "en-IN", "wait"), ("ఒక్క నిమిషం ఆగండి", "te-IN", "wait"),
    ("what's the cricket score", "en-IN", "off_topic"), ("నాకు లోన్ ఇప్పిస్తారా?", "te-IN", "off_topic"),
    ("We sold the hostel last month", "en-IN", "closed"), ("హాస్టల్ అమ్మేశాము", "te-IN", "closed"),
    ("हॉस्टल बंद कर दिया", "hi-IN", "closed"), ("talk to a real person", "en-IN", "human"),
    ("shut up", "en-IN", "hostile"), ("తెలుగులో మాట్లాడండి", "en-IN", "language"),
])
def test_detects(text, lang, kind):
    assert detect(text, lang)[0] == kind


@pytest.mark.parametrize("text,lang", [
    ("sorry, no", "en-IN"), ("yes one minute", "en-IN"), ("gate closes at 10", "en-IN"),
    ("Two sharing has four beds free", "en-IN"), ("అవును చెప్పండి", "te-IN"), ("I don't speak Hindi", "en-IN"),
    ("are you a human?", "en-IN"),  # a question, not a request for a human
])
def test_answers_are_not_interruptions(text, lang):
    hit = detect(text, lang)
    assert hit is None or hit[0] == "robot"


def test_landmarks_are_answers_in_free_text_steps():
    assert detect("near the cricket stadium", "en-IN") == ("off_topic", None)
    assert detect("near the cricket stadium", "en-IN", free_text=True) is None


def test_language_request_ignores_negated_clause():
    assert wanted_language("I don't know English, speak Telugu", "en-IN") == "te-IN"
    assert wanted_language("I don't speak Hindi", "en-IN") is None


def test_who_question_is_answered_then_call_goes_on():
    s, said = refresh("en-IN", ["Who is this?", "ok go ahead", "two sharing 4, three sharing full", "yes"])
    assert "automated assistant" in said[1] and said[1].endswith("?")
    assert s.outcome.status == "confirmed" and s.outcome.counts == {"v1": 4, "v2": 0}


def test_answer_and_question_together():
    s, said = refresh("en-IN", ["Yes, who is this?"])
    assert "automated assistant" in said[1] and "How many beds" in said[1]


def test_small_talk_never_echoed_and_question_repeated():
    s, said = refresh("en-IN", ["yes", "what's the cricket score today?"])
    assert "only help with your hostel listing" in said[2] and "cricket" not in said[2].lower()
    assert "How many beds" in said[2] and not s.done


def test_sold_hostel_ends_call_without_counts():
    s, said = refresh("te-IN", ["హాస్టల్ అమ్మేశాము"])
    assert s.outcome.status == "closed" and s.outcome.counts == {} and "వెబ్సైట్" in said[1]


def test_wrong_number_on_refresh():
    s, _ = refresh("en-IN", ["wrong number"])
    assert s.outcome.status == "wrong_number"


def test_language_switch_mid_call():
    s, said = refresh("en-IN", ["Can you speak in Telugu?", "అవును", "టూ షేరింగ్ లో రెండు, త్రీ షేరింగ్ ఫుల్", "అవును"])
    assert s.ctx.language == "te-IN" and "నమస్తే" in said[1]
    assert s.outcome.status == "confirmed" and s.outcome.counts == {"v1": 2, "v2": 0}


def test_wait_then_answer_is_not_a_miss():
    s, said = refresh("en-IN", ["yes", "wait, let me check", "two sharing 4, three sharing full", "yes"])
    assert "take your time" in said[2] and s.outcome.status == "confirmed"


def test_silence_at_greeting_is_not_a_yes():
    s, said = refresh("en-IN", ["..."])
    assert said[1].startswith("Sorry, I didn't catch that")


def test_too_many_interruptions_close_politely():
    s, _ = refresh("en-IN", ["yes"] + ["what?"] * 7)
    assert s.outcome.status == "unconfirmed"


def test_abuse_ends_and_opts_out():
    s, _ = refresh("en-IN", ["yes", "shut up idiot"])
    assert s.outcome.status == "opted_out" and "hostile" in s.outcome.notes


def test_onboarding_closed_and_not_interested():
    assert onboarding("en-IN", ["We closed the PG last year"])[0].outcome.status == "not_running"
    assert onboarding("te-IN", ["ఆసక్తి లేదు"])[0].outcome.status == "declined"


def test_onboarding_cost_question_then_yes():
    s, said = onboarding("en-IN", ["yes", "I am the owner", "Is it free? Any commission?", "ok go ahead"])
    assert "completely free" in said[3] and s.step.value == "GENDER"


def test_onboarding_off_topic_keeps_the_step():
    s, said = onboarding("en-IN", ["yes", "owner", "ok", "boys", "two sharing", "who will win the election?"])
    assert "only help" in said[-1] and s.step.value == "ROOM_PRICE" and "election" not in said[-1]


# ---- bugs the scenario lab found (scripts/scenario_lab.py), kept fixed here
from app.core.numbers import normalize_numbers, rule_all_rooms, rule_extract, rule_extract_zeros  # noqa: E402

PAIRS = [("v1", "2 Sharing AC"), ("v2", "3 Sharing Non-AC")]


def test_silence_never_reaches_the_llm_or_invents_answers():
    s, said = onboarding("en-IN", ["yes", "owner", "ok", "boys", "two sharing", "7500", "20", "3", "yes", "lunch",
                                   "veg", "...", "...", "..."])
    assert s.data.amenities == [] and "skipped:AMENITIES" in s.outcome.notes


def test_vaddu_is_a_no():
    s, _ = refresh("te-IN", ["అవును", "టూ షేరింగ్ లో 4, త్రీ షేరింగ్ ఫుల్", "వద్దు"])
    assert s.outcome.status != "confirmed"


def test_same_as_before_keeps_listed_numbers():
    s, _ = refresh("en-IN", ["yes", "Same as before, no change", "yes"])
    assert s.outcome.counts == {"v1": 3, "v2": 1}
    s, _ = refresh("en-IN", ["yes", "Two sharing four free, the rest is the same as before", "yes"])
    assert s.outcome.counts == {"v1": 4, "v2": 1}


def test_all_full_and_same_in_each():
    assert rule_all_rooms(normalize_numbers("Everything is full, no beds free", "en-IN"), ["v1", "v2"]) == {"v1": 0, "v2": 0}
    assert rule_all_rooms(normalize_numbers("అన్నీ ఫుల్ అయిపోయాయి, ఒక్క బెడ్ కూడా ఖాళీ లేదు", "te-IN"), ["v1", "v2"]) == \
        {"v1": 0, "v2": 0}
    assert rule_all_rooms(normalize_numbers("రెండిట్లో నాలుగు నాలుగు ఖాళీ", "te-IN"), ["v1", "v2"]) == {"v1": 4, "v2": 4}


def test_none_word_is_zero_for_that_room():
    text = normalize_numbers("టూ షేరింగ్ లో ఖాళీ లేవు, త్రీ షేరింగ్ లో కూడా లేవు", "te-IN")
    assert {**rule_extract_zeros(text, PAIRS), **rule_extract(text, PAIRS)} == {"v1": 0, "v2": 0}


def test_self_correction_in_one_breath():
    assert rule_extract(normalize_numbers("Two sharing four, no wait, five. Three sharing full", "en-IN"), PAIRS) == \
        {"v1": 5, "v2": 0}
    assert detect("Two sharing four, no wait, five", "en-IN",
                  normalized=normalize_numbers("Two sharing four, no wait, five", "en-IN")) is None


def test_hindi_numbers_on_a_telugu_or_english_call():
    assert normalize_numbers("पांच हज़ार", "te-IN") == "5 हज़ार"
    assert rule_extract(normalize_numbers("दो शेयरिंग में चार बेड खाली हैं, तीन शेयरिंग फुल है", "en-IN"), PAIRS) == \
        {"v1": 4, "v2": 0}
    assert normalize_numbers("do you have", "en-IN") == "do you have"  # romanised Hindi stays out of English


def test_hundreds_in_bed_counts():
    from app.core.onboarding import OnboardingSession
    assert OnboardingSession._count(normalize_numbers("Nine hundred ninety nine", "en-IN")) == 999


def test_dont_know_asks_to_call_back():
    s, said = refresh("en-IN", ["yes", "I don't know, my manager handles that"])
    assert s.outcome.status == "callback" and "call back" in said[-1]


def test_repeated_requests_get_varied_wording():
    s, said = refresh("en-IN", ["yes", "what?", "what?", "what?"])
    assert said[2] != said[3] and said[3] != said[4]


def test_negated_number_is_not_a_correction():
    assert rule_extract(normalize_numbers("కాదు, టూ షేరింగ్ లో ఐదు, నాలుగు కాదు", "te-IN"), PAIRS) == {"v1": 5}


def test_fine_tell_me_after_small_talk():
    s, said = refresh("en-IN", ["Are you married?", "Fine, tell me"])
    assert "Do you have a minute" in said[1] and "Namaste" not in said[1]  # short question, not the whole greeting
    assert "How many beds" in said[2]


# ---- Whisper (CPU) spellings of Telugu interruptions, as heard in the voice lab
@pytest.mark.parametrize("heard,kind", [
    ("మిరు యవరు", "who"), ("దిని కి డబ్బిలు కట్టాలా", "cost"), ("ఎంతా సేపు పడుతుంది", "duration"),
    ("మళ్లి చపపండి", "repeat"), ("హాస్తల అమే సాము", "closed"), ("మనిశితో మాట్లా డాలి", "human"),
    ("ఉక్క నిమిషం ఆగండి.", "wait"), ("నా నంబర్ ఎక్కడ దురికింది.", "source"),
])
def test_sound_alike_telugu(heard, kind):
    assert detect(heard, "te-IN")[0] == kind


def test_sound_alike_language_request():
    assert detect("ఇంగ్లిస్ లో మాచ్ లాదండి.", "te-IN") == ("language", "en-IN")


@pytest.mark.parametrize("heard", [
    "టూ శేరింగ్ లో నాలుబు బెడ్లు ఖాళిగా ఉన్నాయి త్రి శేరింగ్ ఫుల్ ఆయపోయింది", "అవును చపపండి", "శ్రీ సాయి పీజీ",
    "జేఎన్టీయూ మెట్రో దగ్గర", "నా పేరు రమేష్", "వైఫై, హాట్ వాటర్, ఏసీ లేదు", "టిఫిన్ మరియు డిన్నర్", "బాయ్స్",
    "వెజ్ మరియు నాన్ వెజ్", "అవును కరెక్ట", "నేను ఓనర్ ని", "సరే చెప్పండి",
])
def test_sound_alike_leaves_normal_answers_alone(heard):
    assert detect(heard, "te-IN") is None
