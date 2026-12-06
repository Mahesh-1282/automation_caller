from app.core.numbers import detect_intent_keywords, normalize_numbers, rule_extract, sharing_number

V = [("v1", "2 Sharing AC"), ("v2", "3 Sharing Non-AC")]


def test_normalize_telugu_script_and_full():
    out = normalize_numbers("టూ షేరింగ్ లో రెండు బెడ్లు ఖాళీగా ఉన్నాయి, త్రీ షేరింగ్ ఫుల్ అయిపోయింది", "te-IN")
    assert out == "2 షేరింగ్ లో 2 బెడ్లు ఖాళీగా ఉన్నాయి, 3 షేరింగ్ 0 (full) అయిపోయింది"


def test_normalize_tenglish_romanised():
    assert normalize_numbers("2 sharing lo rendu, 3 sharing full ayipoyindi", "te-IN") == "2 sharing lo 2, 3 sharing 0 (full)"


def test_normalize_hindi_and_devanagari_digits():
    assert normalize_numbers("दो शेयरिंग में एक बेड, तीन शेयरिंग फुल", "hi-IN") == "2 शेयरिंग में 1 बेड, 3 शेयरिंग 0 (full)"
    assert normalize_numbers("२ बेड", "hi-IN") == "2 बेड"


def test_normalize_does_not_touch_words_containing_numbers():
    assert normalize_numbers("someone is done", "en-IN") == "someone is done"
    assert normalize_numbers("Whisper heard: has to beds free", "en-IN") == "Whisper heard: has 2 beds free"


def test_sharing_number():
    assert sharing_number("2 Sharing AC") == 2
    assert sharing_number("5-sharing budget") == 5
    assert sharing_number("Single Room") == 1
    assert sharing_number("Dormitory") is None


def test_rule_extract_across_languages():
    assert rule_extract("2 షేరింగ్ లో 2 బెడ్లు ఖాళీగా ఉన్నాయి, 3 షేరింగ్ 0 (full) అయిపోయింది", V) == {"v1": 2, "v2": 0}
    assert rule_extract("2 शेरिंग में 1 बेड खाली है, 3 शेरिंग में 3", V) == {"v1": 1, "v2": 3}
    assert rule_extract("2. Sharing has 2 beds free. 3. Sharing is 0 (full).", V) == {"v1": 2, "v2": 0}


def test_rule_extract_skips_ambiguous_clauses():
    assert rule_extract("2 sharing has 3 or 4 beds", V) == {}              # two candidate counts
    assert rule_extract("2 sharing 1", [("a", "2 Sharing AC"), ("b", "2 Sharing Non-AC")]) == {}  # same number


def test_intent_keywords_priority():
    assert detect_intent_keywords("busy ga unna, తర్వాత కాల్ చేయండి") == "busy"
    assert detect_intent_keywords("ఇకపై కాల్ చేయకండి") == "opt_out"
    assert detect_intent_keywords("नहीं जी") == "no"
    assert detect_intent_keywords("అవును కరెక్ట్") == "yes"
    assert detect_intent_keywords("hmm") is None
