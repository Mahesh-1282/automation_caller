"""Keyword lists for the onboarding call (te / hi / en, scripts + romanised).

Rules decide first; the LLM is asked only when these find nothing.
"""
from __future__ import annotations

import re

from app.core.numbers import _WORD, _contains

ALREADY_LISTED = ["already on tenent", "already listed", "already registered", "already in tenent", "already there",
                  "ఇప్పటికే", "already undi", "already unnam", "पहले से", "pehle se", "पहले ही"]
WRONG_NUMBER = ["wrong number", "not a pg", "no pg", "not a hostel", "రాంగ్ నంబర్", "ఇది పీజీ కాదు", "పీజీ కాదు",
                "गलत नंबर", "ग़लत नंबर", "यह पीजी नहीं", "पीजी नहीं है"]
NOT_INTERESTED = ["not interested", "no interest", "don't want", "do not want", "no need", "not required",
                  "ఇంట్రెస్ట్ లేదు", "ఆసక్తి లేదు", "అవసరం లేదు", "వద్దు", "వద్దండి", "interest ledu", "avasaram ledu",
                  "दिलचस्पी नहीं", "इंटरेस्ट नहीं", "नहीं चाहिए", "ज़रूरत नहीं", "जरूरत नहीं", "interest nahi"]
OWNER = ["owner", "ఓనర్", "యజమాని", "ఓనర్ని", "ఉనర్", "ఉనరని", "ఉనర్ని", "ఓనర్ నే", "मालिक", "ओनर", "malik", "maalik",
         "naane owner"]
MANAGER = ["manager", "మేనేజర్", "मैनेजर", "incharge", "in charge", "ఇంచార్జ్", "इंचार्ज"]
NOT_ROLE = ["staff", "cook", "tenant", "student", "worker", "neither", "కాదు", "నహీ", "नहीं", "नही", "no"]

GENDER = {
    "Boys": ["boys", "gents", "men", "male", "బాయ్స్", "బాయస్", "అబ్బాయిలు", "అబ్బాయిలకు", "జెంట్స్", "लड़कों", "लड़के",
             "बॉयज़", "बॉयज", "ladkon", "ladke", "abbayilu"],
    "Girls": ["girls", "ladies", "women", "female", "గర్ల్స్", "అమ్మాయిలు", "అమ్మాయిలకు", "లేడీస్", "लड़कियों",
              "लड़कियां", "लड़कियाँ", "गर्ल्स", "लेडीज़", "ladkiyon", "ammayilu"],
    "Co-living": ["co-living", "coliving", "co living", "mixed", "both", "కో లివింగ్", "రెండూ", "दोनों",
                  "को-लिविंग", "को लिविंग", "dono", "rendu kalisi"],
}

SINGLE = ["single", "సింగిల్", "सिंगल", "private room"]
DOUBLE = ["double", "డబుల్", "डबल"]
TRIPLE = ["triple", "ట్రిపుల్", "ट्रिपल"]
DORM = ["dorm", "dormitory", "డార్మిటరీ", "డార్మ్", "डॉर्मिटरी", "डोरमेट्री"]

MEALS = {
    "Breakfast": ["breakfast", "tiffin", "టిఫిన్", "బ్రేక్ఫాస్ట్", "బ్రేక్ ఫాస్ట్", "నాష్టా", "नाश्ता", "ब्रेकफास्ट",
                  "nashta", "morning"],
    "Lunch": ["lunch", "లంచ్", "మధ్యాహ్నం", "लंच", "दोपहर", "afternoon"],
    "Dinner": ["dinner", "డిన్నర్", "రాత్రి", "रात", "डिनर", "night", "raatri"],
}
ALL_MEALS = ["all three", "three times", "3 times", "all meals", "3 పూటలు", "మూడు పూటలు", "అన్ని", "తీనోం",
             "तीनों", "3 टाइम", "3 time", "teeno", "all"]

NON_VEG = ["non-veg", "non veg", "nonveg", "non vegetarian", "నాన్ వెజ్", "నాన్వెజ్", "నాన విజ", "నాన్ విజ్",
           "నాన వెజ్", "नॉन वेज", "नॉनवेज",
           "मांसाहारी", "chicken", "చికెన్", "चिकन"]
VEG = ["veg", "vegetarian", "వెజ్", "విజ", "విజ్", "వెజ", "शाकाहारी", "वेज"]
EGG = ["egg", "eggs", "ఎగ్", "గుడ్డు", "గుడ్లు", "अंडा", "अंडे", "एग"]

AMENITY_WORDS = {
    "ac": ["ac", "a/c", "a c", "air condition", "air conditioner", "ఏసీ", "एसी", "ए सी"],
    "wifi": ["wifi", "wi-fi", "wi fi", "internet", "వైఫై", "వై ఫై", "విపాయ్", "వైపై", "వైఫ్", "वाईफाई", "वाई-फाई", "वाई फाई"],
    "hot_water": ["hot water", "geyser", "వేడి నీళ్లు", "వేడి నీళ్ళు", "హాట్ వాటర్", "గీజర్", "गर्म पानी", "गीजर",
                  "हॉट वॉटर"],
    "washing_machine": ["washing machine", "washing", "వాషింగ్ మెషిన్", "వాషింగ్", "वॉशिंग मशीन", "वाशिंग मशीन"],
    "power_backup": ["power backup", "inverter", "generator", "పవర్ బ్యాకప్", "ఇన్వర్టర్", "జనరేటర్", "इन्वर्टर",
                     "पावर बैकअप", "जनरेटर"],
    "cctv": ["cctv", "camera", "cameras", "సీసీటీవీ", "సీసీ కెమెరా", "కెమెరాలు", "సీసీ టీవీ", "सीसीटीवी", "कैमरा"],
    "warden": ["warden", "వార్డెన్", "वार्डन"],
    "parking": ["parking", "పార్కింగ్", "पार्किंग"],
    "lift": ["lift", "elevator", "లిఫ్ట్", "लिफ्ट"],
    "attached_bathroom": ["attached bathroom", "attached bath", "attached washroom", "attached", "అటాచ్డ్ బాత్రూమ్",
                          "అటాచ్డ్", "अटैच बाथरूम", "अटैच्ड"],
    "ro_water": ["ro water", "ro", "drinking water", "ఆర్వో", "ఆర్ ఓ", "आरओ", "आर ओ"],
}
ALL_WORDS = ["everything", "all of them", "all", "అన్నీ", "అన్ని ఉన్నాయి", "సబ్", "सब", "सब कुछ", "sab"]
NEGATION = ["no", "not", "without", "except", "ledu", "levu", "లేదు", "లేవు", "లేదండి", "नहीं", "नही", "nahi",
            "illa", "కాదు"]

NO_DEPOSIT = ["no deposit", "zero deposit", "డిపాజిట్ లేదు", "డిపాజిట్ ఏమీ లేదు", "कोई डिपॉजिट नहीं",
              "डिपॉजिट नहीं", "deposit ledu", "deposit nahi"]
ONE_MONTH = ["one month rent", "1 month rent", "month rent", "నెల అద్దె", "1 నెల", "एक महीने का किराया",
             "1 महीने", "महीने का किराया", "1 month"]

NAME_PREFIXES = [r"my name is", r"i am", r"i'm", r"this is", r"it's", r"name is", r"నా పేరు", r"నేను", r"मेरा नाम",
                 r"मैं", r"naa peru", r"mera naam"]
NAME_SUFFIXES = [r"గారు", r"అండి", r"ji", r"जी", r"है", r"हूँ", r"हूं", r"hai", r"here", r"speaking"]
# titles before a person's name ("Mr. Suresh"); only for people, never PG names ("Sri Sai PG")
HONORIFICS = [r"mr\.?", r"mrs\.?", r"ms\.?", r"dr\.?", r"మిస్టర్", r"मिस्टर", r"श्रीमान", r"श्रीमती"]

_CLAUSES = r"[,;।]|\band\b|\bbut\b|\baur\b|और|लेकिन|మరియు|కానీ"


def find_any(text: str, words: list[str]) -> bool:
    return _contains(text, words)


def gender_of(text: str) -> str | None:
    hits = [g for g, words in GENDER.items() if _contains(text, words)]
    if "Boys" in hits and "Girls" in hits:
        return "Co-living"
    return hits[0] if len(hits) == 1 else ("Co-living" if "Co-living" in hits else None)


def room_label(sharing: int) -> str:
    return {0: "Dormitory", 1: "Single"}.get(sharing, f"{sharing} Sharing" if sharing <= 4 else "5+ Sharing")


def room_types(normalized: str) -> list[int]:
    """'single, 2 and 3 sharing' -> [1, 2, 3]; dormitory -> 0. Ordered by sharing."""
    found: set[int] = set()
    if _contains(normalized, SINGLE):
        found.add(1)
    if _contains(normalized, DOUBLE):
        found.add(2)
    if _contains(normalized, TRIPLE):
        found.add(3)
    if _contains(normalized, DORM):
        found.add(0)
    for m in re.finditer(r"(?<![\d.])(\d{1,2})(?![\d.])", normalized):
        n = int(m.group(1))
        if 1 <= n <= 12:
            found.add(n)
    labels = sorted({min(n, 5) if n >= 5 else n for n in found})
    return labels


def meals_of(normalized: str) -> list[str]:
    if _contains(normalized, ALL_MEALS):
        return list(MEALS)
    return [m for m, words in MEALS.items() if _contains(normalized, words)]


def food_types_of(text: str) -> list[str]:
    out = []
    rest = text
    if _contains(text, NON_VEG):
        out.append("Non-Veg")
        for w in NON_VEG:
            rest = re.sub(rf"(?<!{_WORD}){re.escape(w)}(?!{_WORD})", " ", rest, flags=re.IGNORECASE)
    if _contains(rest, VEG) or _contains(text, ["both", "రెండూ", "दोनों", "dono"]):
        out.insert(0, "Veg")
        if _contains(text, ["both", "రెండూ", "दोनों", "dono"]) and "Non-Veg" not in out:
            out.append("Non-Veg")
    if _contains(text, EGG):
        out.append("Egg")
    return out


def amenities_of(text: str, allowed: list[str]) -> tuple[list[str], list[str]]:
    """Returns (have, explicitly_not). 'wifi and hot water, no AC' -> (['wifi','hot_water'], ['ac'])."""
    have, nope = set(), set()
    clauses = [c for c in re.split(_CLAUSES, text, flags=re.IGNORECASE) if c.strip()]
    for clause in clauses:
        negated = _contains(clause, NEGATION)
        named = {k for k in allowed if _contains(clause, AMENITY_WORDS.get(k, [k.replace("_", " ")]))}
        if not named and not negated and _contains(clause, ALL_WORDS):
            named = set(allowed)
        (nope if negated else have).update(named)
    have -= nope
    return [k for k in allowed if k in have], [k for k in allowed if k in nope]


def clean_name(text: str, max_words: int = 3, person: bool = False) -> str:
    out = text.strip().strip(".!?।")
    for p in NAME_PREFIXES:
        out = re.sub(rf"^\s*{p}\s*", "", out, flags=re.IGNORECASE)
    for s in NAME_SUFFIXES:
        out = re.sub(rf"\s*{s}\s*$", "", out, flags=re.IGNORECASE)
    if person:
        for h in HONORIFICS:
            out = re.sub(rf"^\s*{h}(?!{_WORD})\s*", "", out, flags=re.IGNORECASE)
    words = out.strip(" ,.").split()
    name = " ".join(words[:max_words])
    return name.title() if name.isascii() else name
