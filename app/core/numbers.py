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
    "te": ["ఫుల్", "ఫుల్లు", "ఫుల", "ఫుల్ల", "ఫూల", "ఫూల్", "పుల్", "పుల్లు", "ఖాళీ లేవు", "ఖాళీ లేదు", "ఏమీ లేవు", "full ayipoyindi", "full aipoyindi",
           "khali levu", "emi levu"],
    "hi": ["फुल", "फूल", "फ़ुल", "फूँ", "फूं", "फुल्ल", "भरा हुआ", "भर गया", "कोई खाली नहीं", "koi khali nahi", "bhar gaya"],
}

NUMBER_WORDS = {
    "en": {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
           "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12",
           "thirteen": "13", "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17",
           "eighteen": "18", "nineteen": "19", "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50",
           "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90", "a single": "1",
           "one and a half": "1.5", "two and a half": "2.5"},
    "te": {
        # Telugu script
        "సున్నా": "0", "ఒకటి": "1", "ఒక్కటి": "1", "ఒక్క": "1", "ఒక": "1", "రెండు": "2", "రెండూ": "2", "రిండు": "2",
        "మూడు": "3", "నాలుగు": "4", "ఐదు": "5", "అయిదు": "5", "ఆరు": "6", "ఏడు": "7", "ఎనిమిది": "8",
        "తొమ్మిది": "9", "పది": "10", "పదకొండు": "11", "పన్నెండు": "12", "పదమూడు": "13", "పద్నాలుగు": "14",
        "పదిహేను": "15", "పదహారు": "16", "పదిహేడు": "17", "పద్దెనిమిది": "18", "పంతొమ్మిది": "19",
        "ఇరవై": "20", "ఇరవయ్యి": "20", "ముప్పై": "30", "ముప్ఫై": "30", "నలభై": "40", "యాభై": "50",
        "అరవై": "60", "డెబ్బై": "70", "ఎనభై": "80", "తొంభై": "90",
        # "seven and a half" (ఏడున్నర వేలు = 7,500)
        "ఒకటిన్నర": "1.5", "రెండున్నర": "2.5", "మూడున్నర": "3.5", "నాలుగున్నర": "4.5", "ఐదున్నర": "5.5",
        "ఆరున్నర": "6.5", "ఏడున్నర": "7.5", "ఎనిమిదిన్నర": "8.5", "తొమ్మిదిన్నర": "9.5", "పదిన్నర": "10.5",
        "edunnara": "7.5", "aarunnara": "6.5", "aidunnara": "5.5", "padinnara": "10.5",
        # English numbers spoken in Telugu script (common in Tenglish)
        "జీరో": "0", "వన్": "1", "టూ": "2", "త్రీ": "3", "త్రి": "3", "ఫోర్": "4", "ఫైవ్": "5", "సిక్స్": "6",
        "సెవెన్": "7", "ఎయిట్": "8", "నైన్": "9", "టెన్": "10",
        # Romanised Telugu
        "okati": "1", "okkati": "1", "okka": "1", "oka": "1", "rendu": "2", "moodu": "3", "mudu": "3",
        "nalugu": "4", "naalugu": "4", "aidu": "5", "aaru": "6", "yedu": "7", "enimidi": "8",
        "tommidi": "9", "padi": "10", "padihenu": "15", "iravai": "20", "muppai": "30", "nalabhai": "40",
        "yabhai": "50",
        # Whisper spellings seen on real audio
        "ముపి": "30", "ముప్పి": "30", "మూరు": "3", "నాలుబు": "4", "నాన్బు": "4", "నాల్గు": "4", "నాలుగ": "4",
    },
    "hi": {
        "शून्य": "0", "ज़ीरो": "0", "जीरो": "0", "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5",
        "पाँच": "5", "छह": "6", "छः": "6", "सात": "7", "आठ": "8", "नौ": "9", "दस": "10",
        "ग्यारह": "11", "बारह": "12", "तेरह": "13", "चौदह": "14", "पंद्रह": "15", "पन्द्रह": "15", "सोलह": "16",
        "सत्रह": "17", "अठारह": "18", "उन्नीस": "19", "बीस": "20", "पच्चीस": "25", "तीस": "30", "चालीस": "40",
        "पचास": "50", "साठ": "60", "डेढ़": "1.5", "ढाई": "2.5",
        # 21-99 are irregular words in Hindi, each has to be listed
        "इक्कीस": "21", "बाईस": "22", "तेईस": "23", "चौबीस": "24", "छब्बीस": "26", "सत्ताईस": "27",
        "अट्ठाईस": "28", "अठाईस": "28", "उनतीस": "29", "इकतीस": "31", "बत्तीस": "32", "तैंतीस": "33", "चौंतीस": "34",
        "पैंतीस": "35", "छत्तीस": "36", "सैंतीस": "37", "अड़तीस": "38", "उनतालीस": "39", "इकतालीस": "41",
        "बयालीस": "42", "तैंतालीस": "43", "चवालीस": "44", "पैंतालीस": "45", "छियालीस": "46", "सैंतालीस": "47",
        "अड़तालीस": "48", "उनचास": "49", "इक्यावन": "51", "बावन": "52", "तिरपन": "53", "चौवन": "54", "पचपन": "55",
        "छप्पन": "56", "सत्तावन": "57", "अट्ठावन": "58", "उनसठ": "59", "इकसठ": "61", "बासठ": "62", "तिरसठ": "63",
        "चौंसठ": "64", "पैंसठ": "65", "छियासठ": "66", "सड़सठ": "67", "अड़सठ": "68", "उनहत्तर": "69", "सत्तर": "70",
        "इकहत्तर": "71", "बहत्तर": "72", "तिहत्तर": "73", "चौहत्तर": "74", "पचहत्तर": "75", "छिहत्तर": "76",
        "सतहत्तर": "77", "अठहत्तर": "78", "उन्यासी": "79", "अस्सी": "80", "इक्यासी": "81", "बयासी": "82",
        "तिरासी": "83", "चौरासी": "84", "पचासी": "85", "छियासी": "86", "सत्तासी": "87", "अट्ठासी": "88", "नवासी": "89",
        "नब्बे": "90", "इक्यानवे": "91", "बानवे": "92", "तिरानवे": "93", "चौरानवे": "94", "पचानवे": "95",
        "छियानवे": "96", "सत्तानवे": "97", "अट्ठानवे": "98", "निन्यानवे": "99",
        "वन": "1", "टू": "2", "थ्री": "3", "फोर": "4", "फाइव": "5",
        "ek": "1", "teen": "3", "char": "4", "chaar": "4", "paanch": "5", "panch": "5",
        "saat": "7", "aath": "8", "das": "10", "barah": "12", "pandrah": "15", "bees": "20", "pachees": "25",
        "tees": "30", "chalees": "40", "pachas": "50", "dedh": "1.5", "dhai": "2.5",
        # Whisper spellings seen on real audio
        "चेह": "6", "छे": "6", "बीस्": "20", "बीस्ट": "20",
    },
}

# Devanagari / Telugu digits -> ASCII
_DIGITS = str.maketrans("०१२३४५६७८९౦౧౨౩౪౫౬౭౮౯", "01234567890123456789")


def _lang(language: str) -> str:
    return (language or "en").split("-")[0].lower()


def normalize_numbers(text: str, language: str = "en") -> str:
    """'టూ షేరింగ్ లో రెండు బెడ్లు, త్రీ షేరింగ్ ఫుల్' -> '2 షేరింగ్ లో 2 బెడ్లు, 3 షేరింగ్ 0 (full)'."""
    out = text.translate(_DIGITS)
    out = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", out)  # 7,500 / 1,00,000
    # Whisper often writes "two beds" as "to beds" / "too beds", and Telugu "టూ" as "తూ"
    out = re.sub(r"\b(?:to|too)\s+(beds?|rooms?)\b", r"2 \1", out, flags=re.IGNORECASE)
    out = re.sub(rf"(?<!{_WORD})(?:తూ|తు|టు)(?=\s*{_SHARING})", "2", out)
    # "ఏడు నర వేలు" / "పదినారా": Whisper splits or bends "<number>న్నర" (and a half)
    halves = {"ఒకటి": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8,
              "తొమ్మిది": 9, "పది": 10, "పదిన": 10}
    out = re.sub(rf"(?<!{_WORD})({'|'.join(sorted(halves, key=len, reverse=True))})\s*(?:న్నర|నర|నారా|నాయా|నరా|న నరా)",
                 lambda m: f"{halves[m.group(1)]}.5", out)
    lang = _lang(language)
    for code in dict.fromkeys([lang, "en"]):  # own language first, English always
        # placeholder, so the English pass can't rewrite the "full" in "0 (full)" again
        out = _sub_words(out, {w: "\x00\x01\x00" for w in FULL_WORDS.get(code, [])})
        out = _sub_words(out, NUMBER_WORDS.get(code, {}))
    # Owners switch language mid-call ("पांच हज़ार" on a Telugu call). Other languages' words in their own
    # script can't be mistaken for anything else; their romanised forms can ("do" = 2 in Hindi), so skip those.
    for code in [c for c in NUMBER_WORDS if c not in (lang, "en")]:
        out = _sub_words(out, {w: "\x00\x01\x00" for w in FULL_WORDS.get(code, []) if not w.isascii()})
        out = _sub_words(out, {w: v for w, v in NUMBER_WORDS[code].items() if not w.isascii()})
    # "साथ" (with) is how Whisper writes "सात" (7) before हज़ार / सौ
    out = re.sub(r"साथ(?=\s*(?:हज़ार|हजार|हजाए|सौ))", "7", out)
    # "साढ़े सात" / "saade 7" -> 7.5
    out = re.sub(r"(?:साढ़े|साढे|saade|saadhe|sade)\s*(\d+)", lambda m: f"{int(m.group(1))}.5", out, flags=re.IGNORECASE)
    # "twenty five" -> "20 5" -> 25
    # (not "...20, 3 sharing": a unit followed by a sharing word is a room type)
    out = re.sub(rf"(?<![\d.])([2-9]0)\s+([1-9])(?![\d.])(?!\s*[.\-]?\s*{_SHARING})",
                 lambda m: str(int(m.group(1)) + int(m.group(2))), out, flags=re.IGNORECASE)
    return out.replace("\x00\x01\x00", "0 (full)")


# ----------------------------------------------------------------------------- amounts
_THOUSAND = r"(?:thousand|k|వేలు|వేల|వేళు|వేళ|వెయ్యి|వేయి|हज़ार|हजार|हजाएं|हजाए|hazaar|hazar|hajar|velu|vela|veyyi)"
_HUNDRED = r"(?:hundred|వందలు|వందల|వంద|सौ|sau|vandalu|vanda)"
_LAKH = r"(?:lakhs?|లక్ష|లక్షలు|लाख|laakh)"
_AMOUNT_TOKEN = re.compile(
    rf"(?P<num>\d+(?:\.\d+)?)|(?<!{_WORD})(?P<lakh>{_LAKH})(?!{_WORD})|(?P<th>{_THOUSAND})(?!{_WORD})"
    rf"|(?<!{_WORD})(?P<hu>{_HUNDRED})(?!{_WORD})", re.IGNORECASE)


def amounts(normalized: str) -> list[int]:
    """Money amounts in digit-normalised text: '7 thousand 5 hundred' / '7.5k' / '7 వేల 5 వందలు' -> [7500]."""
    found: list[int] = []
    total, cur, open_, last_mult = 0.0, None, False, None
    for m in _AMOUNT_TOKEN.finditer(normalized):
        if m.group("num"):
            if cur is not None:  # two bare numbers in a row: the first was a complete amount
                found.append(round(total + cur))
                total, last_mult = 0.0, None
            cur = float(m.group("num"))
            open_ = True
            continue
        mult = 100000 if m.group("lakh") else 1000 if m.group("th") else 100
        if mult == 1000 and m.group("th").lower() == "k" and cur is None:
            continue  # a stray "k" is not "one thousand"
        if last_mult is not None and mult >= last_mult and total:
            # "7500, 7500" said twice: a thousand after a thousand starts a new amount
            found.append(round(total))
            total = 0.0
        total += (cur if cur is not None else 1) * mult
        cur, open_, last_mult = None, True, mult
    if open_:
        found.append(round(total + (cur or 0)))
    return [a for a in found if a >= 0]


def parse_amount(normalized: str) -> int | None:
    """Largest amount in the reply ('7500, deposit 5000' gives 7500), or None."""
    vals = amounts(normalized)
    return max(vals) if vals else None


def first_int(normalized: str) -> int | None:
    m = re.search(r"(?<![\d.])(\d+)(?![\d.])", normalized)
    return int(m.group(1)) if m else None


def parse_time(normalized: str) -> str | None:
    """Gate closing time -> '10:30 PM'. Hours 5-11 are taken as evening/night."""
    if re.search(r"24\s*(?:hours|hrs|గంటలు|घंटे)|no (?:time|timing|restriction|curfew)|"
                 r"టైమింగ్ లేదు|కర్ఫ్యూ లేదు|రిస్ట్రిక్షన్ లేదు|कोई टाइम नहीं|कोई समय नहीं|कोई पाबंदी नहीं|"
                 r"कोई रोक नहीं|कोई टाइमिंग नहीं|पाबंदी नहीं|24\s*घंटा", normalized, re.IGNORECASE):
        return "No restriction"
    m = re.search(r"(?<![\d.])(\d{1,2})\s*(?:[:.]|\s(?:గంటల(?:కు)?|gantalaku|gantala|बजे|baje)?)\s*(\d{2})(?![\d.])",
                  normalized, re.IGNORECASE)
    h, mins = (int(m.group(1)), int(m.group(2))) if m else (None, 0)
    if h is None:
        m = re.search(r"(?<![\d.])(\d{1,2})(\.5)?(?![\d])", normalized)
        if not m:
            return None
        h, mins = int(m.group(1)), 30 if m.group(2) else 0
        if re.search(r"half past|and a half", normalized, re.IGNORECASE):
            mins = 30
    if not (0 <= h <= 23 and 0 <= mins < 60):
        return None
    am = bool(re.search(r"\b(?:am|a\.m\.|morning)\b|ఉదయం|सुबह", normalized, re.IGNORECASE))
    if h > 12:
        h, suffix = h - 12, "PM"
    elif h == 12:
        suffix = "AM"  # a gate that closes "at 12" closes at midnight
    else:
        suffix = "AM" if am or h < 5 else "PM"
    return f"{h}:{mins:02d} {suffix}"


def parse_phone_in(normalized: str) -> str | None:
    """A 10-digit Indian mobile said in groups ('98480 22338') -> '+919848022338'."""
    digits = re.sub(r"\D", "", normalized)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return f"+91{digits}" if re.fullmatch(r"[6-9]\d{9}", digits) else None


# Whisper spellings seen on real audio included (శేరిం, షేరింగు ...)
_SHARING = r"(?:sharing|షేరింగ్|శేరింగ్|షేరింగు|శేరింగు|షేరింగ|శేరింగ|షేరిం|శేరిం|शेयरिंग|शेरिंग|शेअरिंग|शेयरिन्ग)"
_CLAUSE_SPLIT = rf"[,;!?।]|\.(?=\s|$)(?!\s*{_SHARING})|(?<!\d)\.|\band\b|\baur\b|\bbut\b|और|मगर|మరియు|మరయు|కానీ"


_ROOM_TALK = re.compile(
    rf"{_SHARING}|(?<!{_WORD})(?:beds?|rooms?|vacan{_WORD}*|free|full|బెడ్{_WORD}*|రూమ్{_WORD}*|ఖాళ{_WORD}*|ఫుల్{_WORD}*|"
    rf"పుల్{_WORD}*|बेड|रूम|कमरे|खाली|फुल|फ़ुल)(?!{_WORD})", re.IGNORECASE)


def talks_about_rooms(text: str) -> bool:
    """The reply is about beds / rooms, so it is a (maybe misheard) answer, never small talk."""
    return bool(_ROOM_TALK.search(text))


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
    last_vid, correcting = None, False
    for clause in re.split(_CLAUSE_SPLIT, normalized, flags=re.IGNORECASE):
        refs = [(m, int(m.group(1))) for m in re.finditer(rf"(?<!\d)(\d+)\s*[.\-]?\s*{_SHARING}", clause, re.IGNORECASE)]
        if not refs:
            # "2 sharing 4, no wait, 5": a bare number right after a correction word fixes the room just named
            plain = clause.replace("0 (full)", "0")
            nums = list(re.finditer(r"(?<!\d)\d+(?!\d)", plain))
            marker = _pattern_pos(plain, CORRECTION_WORDS)
            # "no wait, 5" corrects; "5, 4 kaadu" ("not 4") negates the number before the marker: ignore that
            if marker is not None and (not nums or marker < nums[0].start()):
                correcting = True
            if correcting and last_vid and len(nums) == 1 and (marker is None or marker < nums[0].start()):
                found[last_vid] = int(nums[0].group())
                correcting = False
            continue
        correcting = False
        if len(refs) != 1 or len(by_num.get(refs[0][1], [])) != 1:
            last_vid = None
            continue
        m, num = refs[0]
        last_vid = by_num[num][0]
        rest = clause[: m.start()] + " " + clause[m.end():]
        counts = re.findall(r"(?<!\d)\d+(?!\d)", rest)
        if len(counts) == 1:
            found[last_vid] = int(counts[0])
    return found


def _pattern_pos(text: str, words: list[str]) -> int | None:
    """Where the first of `words` starts in text (word boundaries as in _contains), or None."""
    low = text.lower()
    hits = [m.start() for w in words
            for m in [re.search(rf"(?<!{_WORD}){re.escape(w.lower())}(?!{_WORD})", low)] if m]
    return min(hits) if hits else None


CORRECTION_WORDS = ["no wait", "wait", "sorry", "i mean", "actually", "no no", "కాదు కాదు", "కాదు", "సారీ", "అంటే",
                    "नहीं नहीं", "मतलब", "सॉरी"]


NONE_WORDS = ["no", "none", "nil", "nothing", "లేవు", "లేదు", "కూడా లేవు", "నిల్", "नहीं", "नही", "कोई नहीं"]
ALL_WORDS = ["everything", "all", "all rooms", "both", "every room", "అన్నీ", "అన్ని", "అన్నిట్లో", "రెండూ", "సబ్",
             "सब", "सारे", "सभी", "दोनों", "sab"]
EACH_WORDS = ["each", "in each", "both", "in both", "every room", "రెండిట్లో", "రెండింటిలో", "రెండింట్లో", "అన్నిట్లో",
              "అన్నింటిలో", "రెండిటిలో", "दोनों में", "हर एक में", "सब में", "हर रूम में"]
SAME_AS_BEFORE = ["same as before", "same as last time", "no change", "nothing changed", "no changes", "still the same",
                  "same only", "rest same", "rest is same", "rest is the same", "others same", "same as earlier",
                  "ముందు లాగే", "ముందులాగే", "అలాగే ఉంది", "ఏమీ మారలేదు", "మార్పు లేదు", "మిగతావి అలాగే", "పాతదే",
                  "पहले जैसा", "पहले जैसे", "कोई बदलाव नहीं", "वैसा ही", "वही है", "बाकी वही", "बाकी सब वही"]
DONT_KNOW = ["don't know", "do not know", "dont know", "no idea", "not sure", "can't say", "cannot say",
             "manager knows", "తెలియదు", "తెలీదు", "ఐడియా లేదు", "చెప్పలేను", "पता नहीं", "मालूम नहीं", "नहीं पता",
             "pata nahi", "teliyadu"]


def rule_extract_zeros(normalized: str, variants: list[tuple[str, str]]) -> dict[str, int]:
    """'3 sharing lo kooda levu' / '3 sharing none': a clause naming one room type with no number but a
    'none' word means 0 free."""
    by_num: dict[int, list[str]] = {}
    for vid, label in variants:
        n = sharing_number(label)
        if n is not None:
            by_num.setdefault(n, []).append(vid)
    found: dict[str, int] = {}
    for clause in re.split(_CLAUSE_SPLIT, normalized, flags=re.IGNORECASE):
        refs = [int(m.group(1)) for m in re.finditer(rf"(?<!\d)(\d+)\s*[.\-]?\s*{_SHARING}", clause, re.IGNORECASE)]
        if len(refs) != 1 or len(by_num.get(refs[0], [])) != 1:
            continue
        rest = re.sub(rf"(?<!\d)\d+\s*[.\-]?\s*{_SHARING}", " ", clause, flags=re.IGNORECASE)
        if not re.search(r"\d", rest) and _contains(rest, NONE_WORDS):
            found[by_num[refs[0]][0]] = 0
    return found


def rule_all_rooms(normalized: str, variant_ids: list[str]) -> dict[str, int]:
    """No room type named at all: 'everything is full' -> all 0; '4 in each' -> all 4."""
    if re.search(rf"(?<!\d)\d+\s*[.\-]?\s*{_SHARING}", normalized, re.IGNORECASE):
        return {}
    if "0 (full)" in normalized and _contains(normalized, ALL_WORDS + EACH_WORDS + ["no beds", "0 (full) free"]):
        return {v: 0 for v in variant_ids}
    nums = {int(x) for x in re.findall(r"(?<!\d)\d+(?!\d)", normalized.replace("0 (full)", ""))}
    if len(nums) == 1 and _contains(normalized, EACH_WORDS):
        n = nums.pop()
        return {v: n for v in variant_ids}
    return {}


def has_digits(text: str) -> bool:
    return bool(re.search(r"\d", text))


_YES = ["yes", "yeah", "yep", "correct", "right", "ok", "okay", "sure", "haan", "ha", "avunu", "aunu", "sari",
        "fine", "go ahead", "tell me", "carry on", "proceed", "continue", "please go on",
        "అవును", "కరెక్ట్", "కరెక్టే", "సరే", "ఓకే", "అవునండి", "చెప్పండి",
        "हाँ", "हां", "हा", "जी", "जी हाँ", "सही", "सही है", "ठीक है", "बिल्कुल", "बोलिए", "बताइए",
        # spellings Whisper produced for the words above on real audio
        "అవను", "అవునూ", "అవునా", "ఆను", "అవ్ను", "కరెక్ట", "చపపండి", "చ్పండి", "చెప్పండీ", "సరి", "ఓకె",
        "हाजी", "हांजी", "हाँजी", "हा जी", "ठीक", "ठीक हैं", "टीक है", "theek", "theek hai", "tk"]
_NO = ["no", "nope", "wrong", "not correct", "nahi", "ledu", "kaadu", "vaddu",
       "లేదు", "లేదండి", "కాదు", "కాదండి", "తప్పు", "నహీ", "వద్దు", "వద్దండి", "వద్దులే", "నో",
       "नहीं", "नही", "गलत", "ग़लत", "मत", "नहीं चाहिए"]
_BUSY = ["busy", "later", "call back", "driving", "meeting", "don't disturb", "do not disturb", "not now",
         "బిజీ", "తర్వాత", "డ్రైవింగ్", "tarvata", "డిస్టర్బ్ చేయకండి", "ఇప్పుడు కాదు",
         "बिज़ी", "बिजी", "बाद में", "baad mein", "ड्राइविंग", "परेशान मत", "डिस्टर्ब मत", "अभी नहीं"]
_OPT_OUT = ["don't call", "do not call", "stop calling", "never call", "call cheyyakandi", "call cheyakandi",
            "కాల్ చేయకండి", "కాల్ చెయ్యకండి", "ఫోన్ చేయకండి", "call mat karo", "कॉल मत करो",
            "कॉल मत कीजिए", "फोन मत करो", "फ़ोन मत करो", "दोबारा कॉल मत", "कॉल मत करना", "फोन मत करना",
            "फ़ोन मत करना", "कॉल करना बंद", "फोन करना बंद", "फ़ोन करना बंद", "कॉल बंद करो", "कॉल बंद कीजिए",
            "కాల్ చేయడం ఆపండి", "ఫోన్ చేయడం ఆపండి", "call karna band"]


def _contains(text: str, words: list[str]) -> bool:
    low = text.lower()
    return any(re.search(rf"(?<!{_WORD}){re.escape(w.lower())}(?!{_WORD})", low) for w in words)


def fuzzy_yes_no(text: str) -> str | None:
    """Short replies garbled by speech-to-text ('ఆను' for 'అవును', 'हाजी' for 'हाँ जी').

    Only for replies of at most 3 words, only when the exact rules found nothing, and only
    on words of 3+ characters: close matches to a yes/no word (similarity >= 0.75).
    """
    import difflib

    # Indic-script words only: Whisper hears English yes/no well, and Latin fuzzing misfires ("Sai" ~ "sari")
    words = [w for w in re.findall(r"[\u0900-\u097F\u0C00-\u0C7F]+", text) if len(w) >= 2]
    if not words or len(words) > 3:
        return None
    best: tuple[float, str | None] = (0.0, None)
    for w in words:
        for intent, vocab in (("no", _NO), ("yes", _YES)):
            for v in vocab:
                if len(v) < 3 or " " in v:
                    continue
                r = difflib.SequenceMatcher(None, w, v.lower()).ratio()
                if r > best[0]:
                    best = (r, intent)
    return best[1] if best[0] >= 0.75 else None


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
