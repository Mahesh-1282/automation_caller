"""Deterministic spoken-number normalisation for Telugu, Hindi and English.

Small/free LLMs misread "full ayipoyindi" or "rendu" (preflight showed qwen2.5:7b
returning null for "full"). So before an owner's words reach the LLM, number words
in any script are turned into digits and "full" into "0 (full)". The LLM then only
has to map digits to room types.

Also: keyword detection for yes / no / busy / opt-out, used as a reliable first
pass so the LLM is only consulted when the rules can't tell.
"""
from __future__ import annotations

import re

# Characters that count as part of a word (so "do" inside "doctor" is not matched).
_WORD = r"[\wऀ-ॿఀ-౿]"


def _sub_words(text: str, mapping: dict[str, str]) -> str:
    # longest first so "okkati" wins over "okka"
    for word in sorted(mapping, key=len, reverse=True):
        text = re.sub(rf"(?<!{_WORD}){re.escape(word)}(?!{_WORD})", mapping[word], text, flags=re.IGNORECASE)
    return text


FULL_WORDS = {
    "en": ["fully occupied", "full", "no vacancy", "nothing free", "no beds"],
    "te": ["ఫుల్", "ఫుల్లు", "ఖాళీ లేవు", "ఖాళీ లేదు", "ఏమీ లేవు", "full ayipoyindi", "full aipoyindi",
           "khali levu", "emi levu"],
    "hi": ["फुल", "फूल", "फ़ुल", "भरा हुआ", "भर गया", "कोई खाली नहीं", "koi khali nahi", "bhar gaya"],
}

NUMBER_WORDS = {
    "en": {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
           "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12",
           "a single": "1"},
    "te": {
        # Telugu script
        "సున్నా": "0", "ఒకటి": "1", "ఒక్కటి": "1", "ఒక్క": "1", "ఒక": "1", "రెండు": "2", "రెండూ": "2",
        "మూడు": "3", "నాలుగు": "4", "ఐదు": "5", "అయిదు": "5", "ఆరు": "6", "ఏడు": "7", "ఎనిమిది": "8",
        "తొమ్మిది": "9", "పది": "10",
        # English numbers spoken in Telugu script (common in Tenglish)
        "జీరో": "0", "వన్": "1", "టూ": "2", "త్రీ": "3", "త్రి": "3", "ఫోర్": "4", "ఫైవ్": "5", "సిక్స్": "6",
        "సెవెన్": "7", "ఎయిట్": "8", "నైన్": "9", "టెన్": "10",
        # Romanised Telugu
        "okati": "1", "okkati": "1", "okka": "1", "oka": "1", "rendu": "2", "moodu": "3", "mudu": "3",
        "nalugu": "4", "naalugu": "4", "aidu": "5", "aaru": "6", "yedu": "7", "enimidi": "8",
        "tommidi": "9", "padi": "10",
    },
    "hi": {
        "शून्य": "0", "ज़ीरो": "0", "जीरो": "0", "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5",
        "पाँच": "5", "छह": "6", "छः": "6", "सात": "7", "आठ": "8", "नौ": "9", "दस": "10",
        "वन": "1", "टू": "2", "थ्री": "3", "फोर": "4", "फाइव": "5",
        "ek": "1", "teen": "3", "char": "4", "chaar": "4", "paanch": "5", "panch": "5",
        "saat": "7", "aath": "8",
    },
}

# Devanagari / Telugu digits -> ASCII
_DIGITS = str.maketrans("०१२३४५६७८९౦౧౨౩౪౫౬౭౮౯", "01234567890123456789")


def _lang(language: str) -> str:
    return (language or "en").split("-")[0].lower()


def normalize_numbers(text: str, language: str = "en") -> str:
    """'టూ షేరింగ్ లో రెండు బెడ్లు, త్రీ షేరింగ్ ఫుల్' -> '2 షేరింగ్ లో 2 బెడ్లు, 3 షేరింగ్ 0 (full)'."""
    out = text.translate(_DIGITS)
    # Whisper often writes "two beds" as "to beds" / "too beds"
    out = re.sub(r"\b(?:to|too)\s+(beds?|rooms?)\b", r"2 \1", out, flags=re.IGNORECASE)
    lang = _lang(language)
    for code in dict.fromkeys([lang, "en"]):  # own language first, English always
        # placeholder, so the English pass can't rewrite the "full" in "0 (full)" again
        out = _sub_words(out, {w: "\x00\x01\x00" for w in FULL_WORDS.get(code, [])})
        out = _sub_words(out, NUMBER_WORDS.get(code, {}))
    return out.replace("\x00\x01\x00", "0 (full)")


_SHARING = r"(?:sharing|షేరింగ్|శేరింగ్|शेयरिंग|शेरिंग|शेअरिंग)"
_CLAUSE_SPLIT = r"[,;!?।]|(?<!\d)\.|\band\b|\baur\b|\bbut\b|और|मगर|మరియు|కానీ"


def sharing_number(label: str) -> int | None:
    """'2 Sharing AC' -> 2, 'Single Room' -> 1, 'Dormitory' -> None."""
    m = re.search(r"(\d+)\s*-?\s*sharing", label, re.IGNORECASE)
    if m:
        return int(m.group(1))
    return 1 if re.search(r"\bsingle\b", label, re.IGNORECASE) else None


def rule_extract(normalized: str, variants: list[tuple[str, str]]) -> dict[str, int]:
    """Deterministic '<N> sharing ... <count>' extraction from digit-normalised text.

    variants: [(id, label)]. A clause is used only when it names exactly one room
    type by its sharing number and contains exactly one other number. Room types
    that share a number (2 Sharing AC / 2 Sharing Non-AC) are left to the LLM.
    """
    by_num: dict[int, list[str]] = {}
    for vid, label in variants:
        n = sharing_number(label)
        if n is not None:
            by_num.setdefault(n, []).append(vid)

    found: dict[str, int] = {}
    for clause in re.split(_CLAUSE_SPLIT, normalized, flags=re.IGNORECASE):
        refs = [(m, int(m.group(1))) for m in re.finditer(rf"(?<!\d)(\d+)\s*[.\-]?\s*{_SHARING}", clause, re.IGNORECASE)]
        if len(refs) != 1 or len(by_num.get(refs[0][1], [])) != 1:
            continue
        m, num = refs[0]
        rest = clause[: m.start()] + " " + clause[m.end():]
        counts = re.findall(r"(?<!\d)\d+(?!\d)", rest)
        if len(counts) == 1:
            found[by_num[num][0]] = int(counts[0])
    return found


def has_digits(text: str) -> bool:
    return bool(re.search(r"\d", text))


_YES = ["yes", "yeah", "yep", "correct", "right", "ok", "okay", "sure", "haan", "ha", "avunu", "aunu", "sari",
        "అవును", "కరెక్ట్", "కరెక్టే", "సరే", "ఓకే", "అవునండి", "చెప్పండి",
        "हाँ", "हां", "हा", "जी", "जी हाँ", "सही", "सही है", "ठीक है", "बिल्कुल", "बोलिए", "बताइए"]
_NO = ["no", "nope", "wrong", "not correct", "nahi", "ledu", "kaadu",
       "లేదు", "లేదండి", "కాదు", "తప్పు", "నహీ", "नहीं", "नही", "गलत", "ग़लत"]
_BUSY = ["busy", "later", "call back", "driving", "meeting", "బిజీ", "తర్వాత", "డ్రైవింగ్", "tarvata",
         "बिज़ी", "बिजी", "बाद में", "baad mein", "ड्राइविंग"]
_OPT_OUT = ["don't call", "do not call", "stop calling", "never call", "call cheyyakandi", "call cheyakandi",
            "కాల్ చేయకండి", "కాల్ చెయ్యకండి", "ఫోన్ చేయకండి", "call mat karo", "कॉल मत करो",
            "कॉल मत कीजिए", "फोन मत करो", "फ़ोन मत करो", "दोबारा कॉल मत"]


def _contains(text: str, words: list[str]) -> bool:
    low = text.lower()
    return any(re.search(rf"(?<!{_WORD}){re.escape(w.lower())}(?!{_WORD})", low) for w in words)


def detect_intent_keywords(text: str) -> str | None:
    """Rule-based intent: 'opt_out' | 'busy' | 'no' | 'yes' | None (let the LLM decide)."""
    if _contains(text, _OPT_OUT):
        return "opt_out"
    if _contains(text, _BUSY):
        return "busy"
    if _contains(text, _NO):
        return "no"
    if _contains(text, _YES):
        return "yes"
    return None
