"""Things owners say that are not an answer to the question.

Real people interrupt: "who is this?", "are you a robot?", "say that again", "wait",
"speak Telugu", "we sold the hostel", "what's the cricket score?". Both call types
(refresh and onboarding) check for these first.

What the caller says back is always one of the fixed lines below, followed by the
question it was asking. It never improvises, so it cannot drift into topics that
have nothing to do with the hostel listing, make promises, or give opinions.

Kinds:
  repeat     owner didn't hear the question       -> say the question again (not a miss)
  wait       "one second", "hold on"              -> "Sure, take your time."
  who        "who is this?", "what is Tenent?"    -> who we are + the question
  source     "how did you get my number?"         -> where the number came from + the question
  robot      "are you a robot / a real person?"   -> honest: automated assistant + the question
  cost       "is it free? any commission?"        -> free, no commission + the question
  purpose    "why are you calling?"               -> what the call is for + the question
  duration   "how long will this take?"           -> one minute / three minutes + the question
  scam       "is this a fraud?"                   -> who we are, no money asked + the question
  off_topic  cricket, loans, jokes, politics ...  -> "I can only help with your hostel listing" + the question
  closed     "we sold / closed the hostel"        -> end politely; a human checks before anything changes
  human      "let me talk to a person"            -> end; a person from the team calls back
  hostile    abuse                                -> apologise, end, never call again
  language   "speak in Telugu / English / Hindi"  -> switch language, ask again
"""
from __future__ import annotations

import re

from functools import lru_cache

from app.core.numbers import _WORD


@lru_cache(maxsize=None)
def _pattern(words: tuple[str, ...]) -> re.Pattern:
    alts = "|".join(re.escape(w.lower()) for w in sorted(words, key=len, reverse=True))
    return re.compile(rf"(?<!{_WORD})(?:{alts})(?!{_WORD})")


def _contains(text: str, words: list[str]) -> bool:
    """Same word-boundary match as numbers._contains, compiled once per list (this runs on every turn)."""
    return bool(_pattern(tuple(words)).search(text.lower()))

# ---------------------------------------------------------------- what owners say
REPEAT = ["repeat", "say again", "say that again", "come again", "pardon", "didn't hear", "did not hear",
          "didn't get", "not clear", "once more", "what did you say",
          "మళ్ళీ చెప్పండి", "మళ్లీ చెప్పండి", "మళ్లి చెప్పండి", "మళ్లి చపపండి", "మల్లి చెప్పండి", "మల్లి చపపండి", "మల్లీ చెప్పండి", "మళ్ళి చెప్పండి", "మళ్ళీ చెప్పు", "ఇంకోసారి చెప్పండి", "మరోసారి చెప్పండి", "అర్థం కాలేదు",
          "అర్ధం కాలేదు", "వినపడలేదు", "వినిపించలేదు", "malli cheppandi", "artham kaledu",
          "फिर से बोलिए", "फिर से बताइए", "दोबारा बोलिए", "दोबारा बताइए", "समझ नहीं आया", "सुनाई नहीं दिया", "फिर से",
          "क्या कहा", "क्या कहा आपने", "क्या बोला", "क्या बोले", "समझा नहीं", "सुना नहीं", "धीरे बोलिए",
          "phir se", "dobara", "kya kaha"]
REPEAT_SHORT = ["what", "sorry", "huh", "hello", "ఏంటి", "ఏమిటి", "ఏంటండి", "హలో", "హాలో", "సారీ", "hallo", "halo", "क्या", "हैलो", "हेलो", "हलो",
                "जी क्या", "सॉरी"]
WAIT = ["wait", "hold on", "one second", "one sec", "just a second", "give me a second", "give me a minute",
        "let me check", "let me see", "చూసి చెప్తాను", "చూసి చెబుతాను", "చెక్ చేసి చెప్తాను", "देख के बताता", "देखकर बताता",
        "देख कर बताता", "चेक करके बताता",
        "ఆగండి", "ఒక్క సెకను", "ఒక్క సెకండ్", "ఒక్క నిమిషం ఆగండి", "ఉండండి", "aagandi", "okka nimisham",
        "रुकिए", "रुको", "एक सेकंड", "एक मिनट रुकिए", "ज़रा रुकिए", "ruko", "ek second"]
WAIT_SHORT = ["one minute", "ఒక్క నిమిషం", "एक मिनट"]
WHO = ["who is this", "who are you", "who's this", "who is calling", "who's calling", "who is speaking",
       "what is tenent", "what's tenent", "which company", "what company", "where are you calling from",
       "మీరు ఎవరు", "ఎవరు మీరు", "ఎవరండి", "మీరు యవరు", "మిరు యవరు", "యవరండి", "ఎవరు మాట్లాడుతున్నారు", "ఎవరు మాట్లాడేది", "ఎక్కడి నుండి", "ఎక్కడ నుండి",
       "ఏ కంపెనీ", "టెనెంట్ అంటే", "tenent ante", "meeru evaru", "evaru",
       "आप कौन", "कौन बोल रहा", "कौन बोल रही", "कौन है", "कहाँ से बोल", "कहां से बोल", "कौन सी कंपनी", "टेनेंट क्या",
       "aap kaun", "kaun bol"]
SOURCE = ["get my number", "got my number", "find my number", "found my number", "where did you get",
          "నా నంబర్ ఎక్కడ", "నంబర్ ఎలా వచ్చింది", "నంబర్ ఎక్కడ దొరికింది", "నా నెంబర్ ఎక్కడ", "నంబర్ ఎవరు ఇచ్చారు",
          "मेरा नंबर कहाँ", "मेरा नंबर कहां", "नंबर कहाँ से मिला", "नंबर कहां से मिला", "नंबर किसने दिया"]
ROBOT = ["robot", "are you human", "are you a human", "real person", "are you a machine", "is this a recording",
         "is this recorded voice", "are you ai", "are you an ai", "artificial intelligence", "computer voice",
         "your name", "who am i talking to",
         "రోబో", "రోబోట్", "రోబోనా", "రోబోటా", "మనిషా", "మనిషేనా", "కంప్యూటర్ ఆ", "కంప్యూటరా", "మెషినా", "మీ పేరు",
         "रोबोट", "इंसान हो", "इंसान हैं", "मशीन हो", "मशीन है", "कंप्यूटर", "आपका नाम"]
COST = ["how much does it cost", "how much do i pay", "do i have to pay", "do i need to pay", "any charges",
        "any charge", "any fee", "any fees", "is it free", "is this free", "how much commission", "any commission",
        "what is the fee", "what's the fee", "subscription",
        "ఎంత కట్టాలి", "డబ్బులు కట్టాలా", "డబ్బులు ఇవ్వాలా", "ఛార్జ్ ఎంత", "చార్జీ ఎంత", "ఫ్రీనా", "ఫ్రీ ఆ", "కమిషన్ ఎంత",
        "ఏమైనా చార్జీలు", "ఏమైనా ఛార్జీలు", "ఎంత ఇవ్వాలి",
        "पैसे लगेंगे", "पैसा लगेगा", "कितना लगेगा", "कितने पैसे", "चार्ज कितना", "फ्री है क्या", "कमीशन कितना",
        "कोई चार्ज", "पैसे देने"]
PURPOSE = ["why are you calling", "why did you call", "what is this about", "what is this call about",
           "what's this about", "why do you need", "what do you want", "reason for the call", "what is the purpose",
           "ఎందుకు కాల్", "ఎందుకు ఫోన్", "ఎందుకు చేశారు", "ఏం కావాలి", "దేని గురించి", "ఎందుకు అడుగుతున్నారు",
           "क्यों कॉल", "किस बारे में", "क्या चाहिए", "क्यों पूछ", "किस लिए"]
DURATION = ["how long", "how much time", "how many minutes", "will it take long", "ఎంత సేపు", "ఎంతసేపు",
            "ఎంత టైమ్", "ఎంత టైం", "ఎన్ని నిమిషాలు", "कितना समय", "कितनी देर", "कितने मिनट", "कितना टाइम"]
SCAM = ["fraud", "scam", "fake call", "cheat", "spam", "ఫ్రాడ్", "ఫ్రాడ్ కాల్", "మోసం", "స్కామ్", "फ्रॉड", "धोखा", "स्कैम", "फर्जी"]
OFF_TOPIC = ["cricket", "match score", "weather", "movie", "film", "politics", "election", "joke", "song",
             "loan", "credit card", "insurance", "marriage", "married", "girlfriend", "boyfriend", "lottery",
             "bitcoin", "stock market", "horoscope", "recipe", "news", "where do you live", "how old are you",
             "i need a room", "looking for a room", "looking for a hostel", "i want a room",
             "క్రికెట్", "సినిమా", "వాతావరణం", "రాజకీయ", "ఎలక్షన్", "లోన్", "పెళ్లి", "పెళ్ళి", "జోక్", "పాట", "లాటరీ",
             "రూమ్ కావాలి", "హాస్టల్ కావాలి", "లోన్ ఇప్పిస్తారా", "క్రికెట్ స్కోర్",
             "क्रिकेट", "फिल्म", "मौसम", "राजनीति", "चुनाव", "लोन", "शादी", "चुटकुला", "गाना", "लॉटरी", "कमरा चाहिए"]
# "closed" alone is not enough ("the gate is closed at 10"): it needs the hostel/PG or a clear verb
CLOSED = ["sold the hostel", "sold the pg", "sold it", "we sold", "i sold", "hostel is sold", "pg is sold",
          "hostel closed", "pg closed", "closed the hostel", "closed the pg", "hostel is closed", "pg is closed",
          "shut down", "shutdown", "no longer running", "not running anymore", "not running any more",
          "stopped running", "don't run the hostel", "do not run the hostel", "no hostel now", "there is no hostel",
          "hostel is not there", "under renovation",
          "అమ్మేశాను", "అమ్మేశాం", "అమ్మేసాను", "అమ్మేసాం", "అమ్మేశాము", "అమ్మేసాము", "అమ్మేశారు",
          "హాస్టల్ మూసేశాం", "హాస్టల్ మూసేసాం", "హాస్టల్ మూసేశాము", "పీజీ మూసేశాం", "హాస్టల్ క్లోజ్ చేశాం",
          "హాస్టల్ క్లోజ్ చేసాం", "హాస్టల్ క్లోజ్ అయింది", "హాస్టల్ క్లోజ్ అయిపోయింది", "పీజీ క్లోజ్ చేశాం",
          "హాస్టల్ లేదు", "హాస్టల్ ఇప్పుడు లేదు", "హాస్టల్ నడపడం లేదు", "నడపడం లేదు", "పీజీ లేదు", "రెనోవేషన్",
          "hostel ledu", "hostel close chesam", "close chesam", "close chesamu", "ammesanu", "ammesamu",
          "amme samu", "amme sanu",
          "बेच दिया", "बेच दी", "बंद कर दिया", "बंद कर दी", "बंद हो गया", "बंद हो गई", "हॉस्टल नहीं है",
          "पीजी नहीं है अब", "अब नहीं चलाते", "अब नहीं चलता", "रेनोवेशन"]
HUMAN = ["talk to a human", "talk to a person", "speak to a human", "speak to a person", "talk to a real person",
         "speak to a real person", "talk to someone", "connect me", "customer care", "customer support",
         "your manager", "transfer the call",
         "మనిషితో మాట్లాడాలి", "మనిషితో మాట్లాడతా", "ఎవరైనా మనిషి", "కస్టమర్ కేర్",
         "इंसान से बात", "किसी इंसान", "किसी आदमी से बात", "कस्टमर केयर"]
HOSTILE = ["idiot", "stupid", "nonsense", "shut up", "bloody", "useless fellow", "waste fellow", "get lost",
           "go to hell", "rascal", "bastard",
           "ఛీ", "చెత్త కాల్", "పనికిమాలిన", "నోరు మూసుకో", "దొబ్బెయ్", "వెధవ", "noru musko", "nor musko",
           "noru mooskо",
           "बकवास", "पागल", "चुप रहो", "चुप कर", "बेवकूफ", "दिमाग खराब", "भाग जा"]
LANGUAGE = {
    "te-IN": ["telugu", "తెలుగు", "తెలుగులో", "telugulo", "तेलुगु", "तेलुगू"],
    "hi-IN": ["hindi", "హిందీ", "హిందీలో", "hindilo", "हिंदी", "हिन्दी"],
    "en-IN": ["english", "ఇంగ్లీష్", "ఇంగ్లిష్", "ఇంగ్లీషులో", "ఇంగ్లీష్లో", "englishlo", "अंग्रेज़ी", "अंग्रेजी", "इंग्लिश"],
}
LANGUAGE_ASK = ["speak", "talk", "please", "lo matladandi", "lo cheppandi", "లో మాట్లాడండి", "లో చెప్పండి", "లో మాట్లాడు",
                "లో అడగండి", "में बात", "में बोलिए", "में बोलो", "में बताइए", "can you", "only", "మాత్రమే", "kya aap",
                "in telugu", "in hindi", "in english"]
NEGATION = ["don't", "dont", "do not", "can't", "cannot", "not", "no", "రాదు", "తెలియదు", "రాదండి", "వద్దు", "నహీ",
            "नहीं", "नही", "मत"]

# ---------------------------------------------------------------- what the caller says back
REPLIES = {
    "en-IN": {
        "repeat": "Sure. ",
        "wait": "Sure, take your time. I'm on the line.",
        "who": "I'm Tenent's automated assistant. Tenent is a free website where students find hostels and PGs. ",
        "source_refresh": "This is the number you registered with Tenent for your listing. ",
        "source_onboarding": "Your PG's number is listed publicly on Google Maps. If you'd rather not be called, "
                             "just say so. ",
        "robot": "Yes, I'm an automated assistant from Tenent, and this call is recorded. ",
        "cost": "It is completely free. There is no fee and no commission. ",
        "scam": "This is a genuine call from Tenent. We never ask for money, OTPs or bank details. ",
        "purpose_refresh": "We keep the free beds on your Tenent listing up to date, so students see the right "
                           "numbers. ",
        "purpose_onboarding": "We list PGs on Tenent for free, so students can call you directly. ",
        "duration_refresh": "It takes just one minute. ",
        "duration_onboarding": "It takes about three minutes. ",
        "off_topic": "Sorry, I can only help with your hostel listing on Tenent. ",
        "closed_refresh": "Okay, thank you for letting us know. Our team will check and take {hostel} off the "
                          "website. Have a good day.",
        "closed_onboarding": "Okay, thank you for letting us know. Sorry to disturb you. Have a good day.",
        "human": "Sure. Someone from the Tenent team will call you back. Thank you.",
        "hostile": "Sorry to disturb you. We will not call you again. Goodbye.",
        "language": "Sure. ",
        "repeat_again": "Let me say that again, slowly. ",
        "off_topic_again": "Let's finish your listing first. ",
        "too_many": "No problem, we will get in touch again. Thank you!",
    },
    "te-IN": {
        "repeat": "సరే. ",
        "wait": "సరే, పర్వాలేదు. నేను లైన్ లో ఉన్నాను.",
        "who": "నేను Tenent ఆటోమేటెడ్ అసిస్టెంట్ ని. Tenent స్టూడెంట్స్ కి హాస్టల్స్, పీజీలు ఉచితంగా చూపించే వెబ్సైట్. ",
        "source_refresh": "మీ లిస్టింగ్ కోసం మీరు Tenent లో ఇచ్చిన నంబర్ ఇది. ",
        "source_onboarding": "మీ పీజీ నంబర్ గూగుల్ మ్యాప్స్ లో పబ్లిక్ గా ఉంది. కాల్స్ వద్దు అంటే చెప్పండి. ",
        "robot": "అవును, నేను Tenent ఆటోమేటెడ్ అసిస్టెంట్ ని, ఈ కాల్ రికార్డ్ అవుతోంది. ",
        "cost": "ఇది పూర్తిగా ఉచితం సార్. ఎలాంటి ఫీజు, కమిషన్ లేదు. ",
        "scam": "ఇది Tenent నుండి నిజమైన కాల్ సార్. మేము ఎప్పుడూ డబ్బులు, ఓటీపీ, బ్యాంక్ వివరాలు అడగము. ",
        "purpose_refresh": "స్టూడెంట్స్ కి సరైన సమాచారం కనిపించాలని మీ Tenent లిస్టింగ్ లో ఖాళీ బెడ్లు అప్డేట్ చేస్తాము. ",
        "purpose_onboarding": "మీ పీజీని Tenent లో ఉచితంగా లిస్ట్ చేస్తాము, స్టూడెంట్స్ మీకు నేరుగా కాల్ చేస్తారు. ",
        "duration_refresh": "ఒక్క నిమిషం మాత్రమే పడుతుంది. ",
        "duration_onboarding": "సుమారు మూడు నిమిషాలు పడుతుంది. ",
        "off_topic": "క్షమించండి సార్, నేను మీ హాస్టల్ లిస్టింగ్ గురించి మాత్రమే సహాయం చేయగలను. ",
        "closed_refresh": "సరే సార్, చెప్పినందుకు ధన్యవాదాలు. మా టీమ్ చెక్ చేసి {hostel} ను వెబ్సైట్ నుండి తీసేస్తుంది. "
                          "శుభదినం!",
        "closed_onboarding": "సరే సార్, చెప్పినందుకు ధన్యవాదాలు. ఇబ్బంది పెట్టినందుకు క్షమించండి. శుభదినం!",
        "human": "సరే సార్, Tenent టీమ్ నుండి ఎవరైనా మీకు మళ్ళీ కాల్ చేస్తారు. ధన్యవాదాలు.",
        "hostile": "ఇబ్బంది పెట్టినందుకు క్షమించండి. ఇకపై మీకు కాల్ చేయము. నమస్తే.",
        "language": "సరే సార్. ",
        "repeat_again": "మళ్ళీ నెమ్మదిగా చెప్తాను. ",
        "off_topic_again": "ముందు మీ లిస్టింగ్ పూర్తి చేద్దాం సార్. ",
        "too_many": "పర్వాలేదు సార్, మేము మళ్ళీ సంప్రదిస్తాము. ధన్యవాదాలు!",
    },
    "hi-IN": {
        "repeat": "जी. ",
        "wait": "जी, कोई बात नहीं। मैं लाइन पर हूँ।",
        "who": "मैं Tenent की ऑटोमेटेड असिस्टेंट हूँ। Tenent एक मुफ़्त वेबसाइट है जहाँ स्टूडेंट्स हॉस्टल और पीजी ढूँढते हैं। ",
        "source_refresh": "यह वही नंबर है जो आपने अपनी लिस्टिंग के लिए Tenent पर दिया था। ",
        "source_onboarding": "आपके पीजी का नंबर गूगल मैप्स पर पब्लिक है। अगर आप कॉल नहीं चाहते तो बता दीजिए। ",
        "robot": "जी हाँ, मैं Tenent की ऑटोमेटेड असिस्टेंट हूँ, और यह कॉल रिकॉर्ड हो रही है। ",
        "cost": "यह बिल्कुल मुफ़्त है। कोई फ़ीस या कमीशन नहीं है। ",
        "scam": "यह Tenent की असली कॉल है। हम कभी पैसे, ओटीपी या बैंक की जानकारी नहीं माँगते। ",
        "purpose_refresh": "हम आपकी Tenent लिस्टिंग पर खाली बेड अपडेट रखते हैं, ताकि स्टूडेंट्स को सही जानकारी मिले। ",
        "purpose_onboarding": "हम पीजी को Tenent पर मुफ़्त में लिस्ट करते हैं, ताकि स्टूडेंट्स आपको सीधे कॉल करें। ",
        "duration_refresh": "बस एक मिनट लगेगा। ",
        "duration_onboarding": "लगभग तीन मिनट लगेंगे। ",
        "off_topic": "माफ़ कीजिए, मैं सिर्फ़ Tenent पर आपके हॉस्टल की लिस्टिंग में मदद कर सकती हूँ। ",
        "closed_refresh": "ठीक है, बताने के लिए धन्यवाद। हमारी टीम जाँच करके {hostel} को वेबसाइट से हटा देगी। "
                          "आपका दिन शुभ हो!",
        "closed_onboarding": "ठीक है, बताने के लिए धन्यवाद। परेशानी के लिए माफ़ कीजिए। आपका दिन शुभ हो!",
        "human": "जी, Tenent टीम से कोई आपको वापस कॉल करेगा। धन्यवाद।",
        "hostile": "परेशानी के लिए माफ़ कीजिए। हम आपको दोबारा कॉल नहीं करेंगे। नमस्ते।",
        "language": "जी. ",
        "repeat_again": "मैं फिर से धीरे बोलती हूँ। ",
        "off_topic_again": "पहले आपकी लिस्टिंग पूरी कर लेते हैं। ",
        "too_many": "कोई बात नहीं, हम फिर संपर्क करेंगे। धन्यवाद!",
    },
}

# questions that may come together with a real answer ("Yes, who is this?"): answer both
INFO_KINDS = ("who", "source", "robot", "cost", "scam", "purpose", "duration")
MAX_INTERRUPTS = 6  # after this many, the call is going nowhere: close politely


def _words(text: str) -> int:
    # \w alone splits Telugu / Devanagari words at vowel signs ("हैलो" would count as 2 words)
    return len(re.findall(rf"{_WORD}+", text))


def wanted_language(text: str, current: str) -> str | None:
    """'Telugu lo matladandi' / 'speak in English' -> the language code asked for, if different.

    A clause with a negation never picks its language: "I don't know English, speak Telugu"
    asks for Telugu, "I don't speak Hindi" asks for nothing."""
    for clause in re.split(r"[,.;!?।]| but | కానీ | लेकिन ", text):
        if not clause.strip() or _contains(clause, NEGATION):
            continue
        for code, names in LANGUAGE.items():
            if code != current and _contains(clause, names):
                if _words(clause) <= 3 or _contains(clause, LANGUAGE_ASK) or re.search(r"(?:లో|में)", clause):
                    return code
    return None


_TIME_PHRASE = re.compile(r"\b1\s*(?:minute|min|second|sec|నిమిషం|సెకను|సెకండ్|मिनट|सेकंड)", re.IGNORECASE)


# ---------------------------------------------------------------- sound-alike match (Telugu / Hindi)
# Whisper on a CPU spells Indic words inconsistently: మీరు -> మిరు, హాస్టల్ -> హాస్తల, మాట్లాడండి -> మాచ్ లాదండి.
# Both sides are reduced to a consonant skeleton (vowels dropped; aspirated, retroflex and sibilant
# consonants folded; doubles collapsed) and compared with difflib. Kinds that END the call need a
# closer match than kinds that just answer a question and carry on.
_FOLD = str.maketrans({
    # Telugu
    "ఖ": "క", "ఘ": "గ", "ఛ": "చ", "ఝ": "జ", "ఠ": "త", "ట": "త", "థ": "త", "ఢ": "ద", "డ": "ద", "ధ": "ద",
    "ఫ": "ప", "భ": "బ", "ష": "స", "శ": "స", "ళ": "ల", "ణ": "న", "ఱ": "ర", "ం": "న", "ఙ": "న", "ఞ": "న",
    # Devanagari
    "ख": "क", "घ": "ग", "छ": "च", "झ": "ज", "ठ": "त", "ट": "त", "थ": "त", "ढ": "द", "ड": "द", "ध": "द",
    "फ": "प", "भ": "ब", "ष": "स", "श": "स", "ण": "न", "ं": "न", "ँ": "न", "ञ": "न", "ङ": "न",
})
_CONSONANT = re.compile(r"[క-హऀ-ॿ]")
_NOT_CONSONANT = re.compile(r"[\u0C3E-\u0C56\u0C05-\u0C14\u0C01-\u0C03\u0C4D\u093E-\u094F\u0904-\u0914\u0901-\u0903"
                            r"\u093C\u0962\u0963]")
_FUZZY_MIN = 4
_FUZZY_KINDS = [("hostile", 0.9), ("closed", 0.9), ("human", 0.9), ("source", 0.82), ("scam", 0.82), ("robot", 0.82),
                ("who", 0.82), ("cost", 0.82), ("purpose", 0.82), ("duration", 0.82), ("off_topic", 0.86),
                ("repeat", 0.82), ("wait", 0.82)]


def skeleton(text: str) -> str:
    t = _NOT_CONSONANT.sub("", text.translate(_FOLD))
    t = "".join(_CONSONANT.findall(t))
    return re.sub(r"(.)\1+", r"\1", t)


@lru_cache(maxsize=None)
def _skeletons(kind: str) -> tuple[str, ...]:
    words = {"hostile": HOSTILE, "closed": CLOSED, "human": HUMAN, "source": SOURCE, "scam": SCAM, "robot": ROBOT,
             "who": WHO, "cost": COST, "purpose": PURPOSE, "duration": DURATION, "off_topic": OFF_TOPIC,
             "repeat": REPEAT, "wait": WAIT}[kind]
    return tuple(sk for sk in {skeleton(w) for w in words if not w.isascii()} if len(sk) >= _FUZZY_MIN)


def _word_starts(text: str) -> tuple[str, set[int]]:
    """The text's skeleton, and where each word starts in it (a match may not begin mid-word:
    "लड़कियों के लिए" hides "क्यों कॉल" from the middle of लड़कियों)."""
    out, starts = "", set()
    for word in re.findall(rf"{_WORD}+", text):
        sk = skeleton(word)
        if sk:
            starts.add(len(out))
            out += sk
    return out, starts


def _close(sk: str, text_sk: str, threshold: float, starts: set[int] | None = None) -> bool:
    import difflib

    n = len(sk)
    if n < 7:  # short skeletons collide easily ("ఎక్కడ నుండి" = కదనద): demand a near-exact match
        threshold = max(threshold, 0.9)
    if n > len(text_sk) + 1:
        return False
    for size in (n - 1, n, n + 1):
        for i in range(0, max(1, len(text_sk) - size + 1)):
            if starts is not None and i not in starts:
                continue
            window = text_sk[i:i + size]
            m = difflib.SequenceMatcher(None, sk, window)
            if m.quick_ratio() >= threshold and m.ratio() >= threshold:
                return True
    return False


@lru_cache(maxsize=None)
def _language_skeletons() -> tuple[tuple[str, str], ...]:
    asks = ["లో మాట్లాడండి", "లో చెప్పండి", "లో మాట్లాడు", "में बात कीजिए", "में बोलिए", "में बात करो"]
    return tuple((code, skeleton(name + " " + ask)) for code, names in LANGUAGE.items()
                 for name in names if not name.isascii() for ask in asks)


def fuzzy_detect(text: str, language: str, free_text: bool = False) -> tuple[str, str | None] | None:
    text_sk, starts = _word_starts(text)
    if len(text_sk) < _FUZZY_MIN - 1:
        return None
    for code, sk in _language_skeletons():
        if code != language and _close(sk, text_sk, 0.85, starts):
            return "language", code
    for kind, threshold in _FUZZY_KINDS:
        if free_text and kind == "off_topic":
            continue
        if any(_close(sk, text_sk, threshold, starts) for sk in _skeletons(kind)):
            return kind, None
    return None


def detect(text: str, language: str, free_text: bool = False, normalized: str | None = None
           ) -> tuple[str, str | None] | None:
    """(kind, extra) for an interruption, or None when the text should be read as an answer.

    free_text: the question wants a name or a landmark ("near the cricket ground"), so topic
    words there are answers, not small talk.
    normalized: the digit-normalised text. When it has numbers ("2 sharing 4, no wait, 5"),
    "wait" / "what" are part of an answer, not an interruption."""
    from app.core.numbers import detect_intent_keywords

    t = text.strip()
    if not t or t == "...":
        return None
    if _contains(t, HOSTILE):
        return "hostile", None
    if _contains(t, CLOSED):
        return "closed", None
    if _contains(t, HUMAN):
        return "human", None
    lang = wanted_language(t, language)
    if lang:
        return "language", lang
    if _contains(t, SOURCE):
        return "source", None
    if _contains(t, SCAM):
        return "scam", None
    if _contains(t, ROBOT):
        return "robot", None
    if _contains(t, WHO):
        return "who", None
    if _contains(t, COST):
        return "cost", None
    if _contains(t, PURPOSE):
        return "purpose", None
    if _contains(t, DURATION):
        return "duration", None
    if not free_text and _contains(t, OFF_TOPIC):
        return "off_topic", None
    if normalized is not None and re.search(r"\d", _TIME_PHRASE.sub(" ", normalized)):
        return None
    # short "what?" / "one minute": only when there is no yes/no in it ("sorry, no" is an answer)
    short = _words(t) <= 3 and not re.search(r"\d", t) and detect_intent_keywords(t) in (None, "busy")
    if _contains(t, REPEAT) or (short and _contains(t, REPEAT_SHORT)):
        return "repeat", None
    if _contains(t, WAIT) or (short and _contains(t, WAIT_SHORT)):
        return "wait", None
    # nothing matched exactly: try sound-alike spellings, but never on a plain yes / no / busy reply
    if not t.isascii() and detect_intent_keywords(t) in (None,):
        return fuzzy_detect(t, language, free_text)
    # ... except that "మళలి చపపండి" has exactly the consonants of "మళ్ళీ చెప్పండి" (its చెప్పండి is also a "yes")
    if not t.isascii() and _words(t) <= 3 and skeleton(t) in _skeletons("repeat"):
        return "repeat", None
    return None


_INFO_WORDS = (WHO, SOURCE, ROBOT, COST, SCAM, PURPOSE, DURATION)


def answer_part(text: str) -> str:
    """What is left of the reply once the side question is taken out, to read yes / no / numbers from.

    "Yes, who is this?" -> "Yes". "How do I know this is not a fraud?" -> "" (its "not" is part of
    the question, not a refusal). When only the sound-alike match found the question, the whole
    reply was the question."""
    from app.core.numbers import _CLAUSE_SPLIT

    parts = [p for p in re.split(_CLAUSE_SPLIT, text, flags=re.IGNORECASE) if p and p.strip()]
    keep = [p.strip() for p in parts if not any(_contains(p, words) for words in _INFO_WORDS)]
    if len(keep) == len(parts):
        return ""
    return ", ".join(keep)


def reply(kind: str, language: str, flow: str, again: bool = False, **fmt) -> str:
    """again: the same kind came up on the turn before, so say it differently (never the same line 3 times)."""
    r = REPLIES[language]
    if again and f"{kind}_again" in r:
        return r[f"{kind}_again"].format(**fmt)
    key = f"{kind}_{flow}" if f"{kind}_{flow}" in r else kind
    return r[key].format(**fmt)
