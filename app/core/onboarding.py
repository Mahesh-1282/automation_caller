"""Onboarding call: a PG that is not on Tenent yet (Tenent brief §1.2).

Script, fixed templates only (te / hi / en):
  DISCLOSE  automated + recorded, "is this <PG>?"
  ROLE      owner or manager? (neither -> ask for the owner's number, read it back)
  PERMISSION 3 minutes, free, no commission
  COLLECT   gender, room types, per room: rent / total beds / free beds, food (meals,
            veg/non-veg), amenities, deposit, gate time, area, owner name
  READBACK  every number read back; "no" -> which detail? -> ask that again -> read back
  CONSENT   (a) list publicly with this number (required) (b) 15-day refresh calls
            (c) WhatsApp/SMS photo link, each recorded with its transcript turn
  CLOSE

Owner text is understood by rules first (app/core/numbers.py, app/core/lexicon.py);
the LLM is asked only when the rules find nothing. Opt-out ends the call at any point.
"""
from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from enum import Enum

from app.core import interrupts
from app.core import lexicon as lx
from app.core.conversation import TEMPLATES as REFRESH_TEMPLATES
from app.core.conversation import spoken_label
from app.core.llm_router import LLMError
from app.core.numbers import (detect_intent_keywords, first_int, fuzzy_yes_no, normalize_numbers, parse_amount,
                              talks_about_rooms,
                              parse_phone_in, parse_time)

MAX_TURNS = 70
MAX_REASKS_PER_STEP = 2
PLAUSIBLE_RENT = (1000, 50000)
DEFAULT_AMENITIES = ["ac", "wifi", "hot_water", "washing_machine", "power_backup", "cctv", "warden", "parking",
                     "lift", "attached_bathroom"]


class Step(str, Enum):
    DISCLOSE = "DISCLOSE"
    ROLE = "ROLE"
    REFERRAL = "REFERRAL"
    REFERRAL_CONFIRM = "REFERRAL_CONFIRM"
    PERMISSION = "PERMISSION"
    PG_NAME = "PG_NAME"
    GENDER = "GENDER"
    ROOM_TYPES = "ROOM_TYPES"
    ROOM_PRICE = "ROOM_PRICE"
    PRICE_CONFIRM = "PRICE_CONFIRM"
    ROOM_TOTAL = "ROOM_TOTAL"
    ROOM_FREE = "ROOM_FREE"
    FOOD = "FOOD"
    MEALS = "MEALS"
    FOOD_TYPE = "FOOD_TYPE"
    AMENITIES = "AMENITIES"
    DEPOSIT = "DEPOSIT"
    GATE = "GATE"
    AREA = "AREA"
    NAME = "NAME"
    READBACK = "READBACK"
    FIX = "FIX"
    CONSENT_LISTING = "CONSENT_LISTING"
    CONSENT_REFRESH = "CONSENT_REFRESH"
    CONSENT_WHATSAPP = "CONSENT_WHATSAPP"
    DONE = "DONE"


REQUIRED = {Step.DISCLOSE, Step.ROLE, Step.PERMISSION, Step.GENDER, Step.ROOM_TYPES, Step.ROOM_PRICE,
            Step.PRICE_CONFIRM, Step.ROOM_TOTAL, Step.ROOM_FREE, Step.READBACK, Step.FIX, Step.CONSENT_LISTING}
EARLY = {Step.DISCLOSE, Step.ROLE, Step.PERMISSION}


@dataclass
class Room:
    sharing: int  # 0 = dormitory, 1 = single, 5 = "5+"
    price: int | None = None
    total_beds: int | None = None
    free_beds: int | None = None
    price_checked: bool = False

    @property
    def label(self) -> str:
        return lx.room_label(self.sharing)


@dataclass
class OnboardingData:
    pg_name: str = ""
    owner_name: str = ""
    role: str = ""  # owner | manager
    gender: str | None = None
    rooms: list[Room] = field(default_factory=list)
    food_available: bool | None = None
    meals: list[str] = field(default_factory=list)
    food_type: list[str] = field(default_factory=list)
    amenities: list[str] = field(default_factory=list)
    deposit: int | None = None
    entry_time: str | None = None
    area_text: str = ""
    referred_phone: str | None = None
    consent: dict = field(default_factory=lambda: {"listing": False, "refresh_calls": False, "whatsapp_sms": False})
    consent_turns: dict = field(default_factory=dict)  # consent key -> transcript index of the owner's "yes"

    def claims_text(self) -> str:
        lines = [f"- gender: {self.gender}"]
        lines += [f"- {r.label}: rent {r.price}, total beds {r.total_beds}, "
                  f"free beds {r.free_beds}{' (full)' if r.free_beds == 0 else ''}" for r in self.rooms]
        if self.deposit is not None:
            lines.append(f"- deposit: {self.deposit}")
        lines.append(f"- food: {'yes ' + ','.join(self.meals + self.food_type) if self.food_available else 'no'}")
        lines.append(f"- listing consent: {'yes' if self.consent.get('listing') else 'no'}")
        return "\n".join(lines)


@dataclass
class OnboardingContext:
    lead_id: str
    language: str  # te-IN / hi-IN / en-IN
    pg_name: str = ""  # Places displayName, live only; "" -> ask the owner
    area_name: str = ""
    amenities: list[tuple[str, str]] = field(default_factory=list)  # (key, label) from GET /amenities


@dataclass
class OnboardingOutcome:
    status: str = "in_progress"  # completed | declined | opted_out | not_owner | wrong_number | already_listed |
    #                              callback | dropped | unconfirmed | not_running
    readback_confirmed: bool = False
    transcript: list[dict] = field(default_factory=list)
    llm_calls: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- templates
T = {
    "en-IN": {
        "disclose": "Namaste, this is an automated call from Tenent, and this call is recorded. Tenent is a free "
                    "hostel-listing website. Am I speaking with {pg}?",
        "disclose_noname": "Namaste, this is an automated call from Tenent, and this call is recorded. Tenent is a "
                           "free hostel-listing website. Do you run a PG or hostel?",
        "role": "Are you the owner or the manager?",
        "referral": "Could you please share the owner's phone number?",
        "referral_confirm": "The owner's number is {digits}. Is that right?",
        "close_referral": "Thank you! We will call the owner. Have a good day.",
        "close_no_referral": "No problem, thank you for your time.",
        "permission": "Can I take 3 minutes to list your PG on Tenent for free? Students will call you directly, "
                      "there is no commission.",
        "pg_name": "What is the name of your PG?",
        "gender": "Is it for boys, girls, or co-living?",
        "room_types": "Which room types do you have? For example single, 2 sharing, 3 sharing.",
        "room_price": "For {room}, what is the monthly rent per person?",
        "price_confirm": "Sorry, is the monthly rent for {room} {price} rupees?",
        "room_total": "How many beds are there in total in {room}?",
        "room_free": "And how many {room} beds are free right now?",
        "food": "Do you provide food?",
        "meals": "Which meals: breakfast, lunch, dinner?",
        "food_type": "Is the food veg, non-veg, or both?",
        "amenities": "Which of these do you have: {list}?",
        "deposit": "How much is the security deposit?",
        "gate": "What time does the gate close at night?",
        "area": "Near which metro station, college or landmark is the PG?",
        "name": "May I know your name, please?",
        "readback": "Let me read it back. {summary}. Is everything correct?",
        "fix": "Sorry about that. Which detail is wrong: rent, beds, food, deposit or gate time?",
        "consent_listing": "Shall we list {pg} publicly on Tenent with this phone number, so students can call you?",
        "consent_refresh": "Can we call you every 15 days to update the free beds?",
        "consent_whatsapp": "Can we send you a WhatsApp or SMS link to add photos?",
        "close_ok": "Thank you! You will get an SMS or WhatsApp with a Telegram link to add photos. Your listing "
                    "goes live after photos and a quick check.",
        "close_ok_nolink": "Thank you! Your listing goes live after a quick check. To add photos, open the Tenent "
                           "Partner bot on Telegram.",
        "close_declined": "No problem. Thank you for your time. Have a good day.",
        "close_no_listing": "Understood, we will not list it. Thank you for your time.",
        "close_already": "Great, you are already with us. Thank you!",
        "close_wrong": "Sorry for the trouble. Have a good day.",
        "close_unconfirmed": "No problem, we will get in touch again. Thank you!",
        "gender_words": {"Boys": "boys PG", "Girls": "girls PG", "Co-living": "co-living"},
        "sorry_number": "Sorry, I didn't catch the number. Could you say it slowly, in English digits? ",
        "room_item": "{room}: rent {price} rupees, {total} beds, {free} free",
        "room_item_full": "{room}: rent {price} rupees, {total} beds, full",
        "food_yes": "food: {items}",
        "food_no": "no food",
        "deposit_item": "deposit {deposit} rupees",
        "gate_item": "gate closes at {time}",
        "amen_item": "{list} available",
        "join": ", ",
        "meal_words": {"Breakfast": "breakfast", "Lunch": "lunch", "Dinner": "dinner"},
        "type_words": {"Veg": "veg", "Non-Veg": "non-veg", "Egg": "egg"},
        "amen_words": {},
    },
    "te-IN": {
        "disclose": "నమస్తే, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. Tenent ఉచితంగా హాస్టల్స్ "
                    "లిస్ట్ చేసే వెబ్సైట్. ఇది {pg} నా?",
        "disclose_noname": "నమస్తే, ఇది Tenent నుండి ఆటోమేటెడ్ కాల్, ఈ కాల్ రికార్డ్ అవుతోంది. Tenent ఉచితంగా "
                           "హాస్టల్స్ లిస్ట్ చేసే వెబ్సైట్. మీరు పీజీ లేదా హాస్టల్ నడుపుతున్నారా?",
        "role": "మీరు ఓనర్ గారా లేదా మేనేజర్ గారా?",
        "referral": "ఓనర్ గారి ఫోన్ నంబర్ చెప్తారా?",
        "referral_confirm": "ఓనర్ గారి నంబర్ {digits}, కరెక్టేనా?",
        "close_referral": "ధన్యవాదాలు, మేము ఓనర్ గారికి కాల్ చేస్తాము. శుభదినం!",
        "close_no_referral": "పర్వాలేదు, మీ సమయానికి ధన్యవాదాలు.",
        "permission": "మీ పీజీని Tenent లో ఉచితంగా లిస్ట్ చేయడానికి 3 నిమిషాలు మాట్లాడొచ్చా? స్టూడెంట్స్ మీకు "
                      "నేరుగా కాల్ చేస్తారు, ఎలాంటి కమిషన్ లేదు.",
        "pg_name": "మీ పీజీ పేరు ఏమిటి?",
        "gender": "ఇది బాయ్స్ పీజీనా, గర్ల్స్ పీజీనా, లేక కో-లివింగ్ ఆ?",
        "room_types": "మీ దగ్గర ఏ రూమ్ టైప్స్ ఉన్నాయి? ఉదాహరణకు సింగిల్, టూ షేరింగ్, త్రీ షేరింగ్.",
        "room_price": "{room} కి ఒక్కరికి నెల అద్దె ఎంత?",
        "price_confirm": "క్షమించండి, {room} నెల అద్దె {price} రూపాయలా?",
        "room_total": "{room} లో మొత్తం ఎన్ని బెడ్లు ఉన్నాయి?",
        "room_free": "{room} లో ఇప్పుడు ఎన్ని బెడ్లు ఖాళీగా ఉన్నాయి?",
        "food": "మీరు భోజనం ఇస్తారా?",
        "meals": "ఏ పూటలు? టిఫిన్, లంచ్, డిన్నర్?",
        "food_type": "భోజనం వెజ్ ఆ, నాన్ వెజ్ ఆ, లేక రెండూనా?",
        "amenities": "వీటిలో ఏవేవి ఉన్నాయి: {list}?",
        "deposit": "సెక్యూరిటీ డిపాజిట్ ఎంత?",
        "gate": "రాత్రి గేట్ ఎన్ని గంటలకు క్లోజ్ చేస్తారు?",
        "area": "మీ పీజీ ఏ మెట్రో స్టేషన్ లేదా కాలేజ్ దగ్గర ఉంది?",
        "name": "మీ పేరు చెప్తారా?",
        "readback": "ఒకసారి చదివి వినిపిస్తాను. {summary}. అన్నీ కరెక్టేనా?",
        "fix": "క్షమించండి. ఏది తప్పు: అద్దె, బెడ్లు, భోజనం, డిపాజిట్, లేక గేట్ టైమ్?",
        "consent_listing": "{pg} ను ఈ ఫోన్ నంబర్ తో Tenent లో పబ్లిక్ గా లిస్ట్ చేయొచ్చా? స్టూడెంట్స్ మీకు కాల్ చేస్తారు.",
        "consent_refresh": "ఖాళీ బెడ్లు అప్డేట్ చేయడానికి ప్రతి 15 రోజులకు ఒకసారి కాల్ చేయొచ్చా?",
        "consent_whatsapp": "ఫోటోలు యాడ్ చేయడానికి వాట్సాప్ లేదా ఎస్ఎంఎస్ లో లింక్ పంపించొచ్చా?",
        "close_ok": "ధన్యవాదాలు! ఫోటోలు యాడ్ చేయడానికి టెలిగ్రామ్ లింక్ తో ఎస్ఎంఎస్ లేదా వాట్సాప్ వస్తుంది. ఫోటోలు, "
                    "చిన్న చెక్ తర్వాత మీ లిస్టింగ్ లైవ్ అవుతుంది.",
        "close_ok_nolink": "ధన్యవాదాలు! చెక్ చేసిన తర్వాత మీ లిస్టింగ్ లైవ్ అవుతుంది. ఫోటోల కోసం టెలిగ్రామ్ లో Tenent "
                           "పార్ట్నర్ బాట్ ఓపెన్ చేయండి.",
        "close_declined": "పర్వాలేదు సార్, మీ సమయానికి ధన్యవాదాలు. శుభదినం!",
        "close_no_listing": "సరే, లిస్ట్ చేయము. మీ సమయానికి ధన్యవాదాలు.",
        "close_already": "చాలా సంతోషం, మీరు ఇప్పటికే మాతో ఉన్నారు. ధన్యవాదాలు!",
        "close_wrong": "క్షమించండి, ఇబ్బంది పెట్టినందుకు. శుభదినం!",
        "close_unconfirmed": "పర్వాలేదు సార్, మేము మళ్ళీ సంప్రదిస్తాము. ధన్యవాదాలు!",
        "gender_words": {"Boys": "బాయ్స్ పీజీ", "Girls": "గర్ల్స్ పీజీ", "Co-living": "కో-లివింగ్"},
        "sorry_number": "క్షమించండి, నంబర్ సరిగ్గా వినపడలేదు. దయచేసి ఆ నంబర్ ఇంగ్లీష్ లో నెమ్మదిగా చెప్పండి. ",
        "room_item": "{room} అద్దె {price} రూపాయలు, మొత్తం {total} బెడ్లు, {free} ఖాళీ",
        "room_item_full": "{room} అద్దె {price} రూపాయలు, మొత్తం {total} బెడ్లు, ఫుల్",
        "food_yes": "భోజనం {items}",
        "food_no": "భోజనం లేదు",
        "deposit_item": "డిపాజిట్ {deposit} రూపాయలు",
        "gate_item": "గేట్ క్లోజింగ్ టైమ్ {time}",
        "amen_item": "{list} ఉన్నాయి",
        "join": ", ",
        "meal_words": {"Breakfast": "టిఫిన్", "Lunch": "లంచ్", "Dinner": "డిన్నర్"},
        "type_words": {"Veg": "వెజ్", "Non-Veg": "నాన్ వెజ్", "Egg": "ఎగ్"},
        "amen_words": {"ac": "ఏసీ", "wifi": "వైఫై", "hot_water": "హాట్ వాటర్", "washing_machine": "వాషింగ్ మెషిన్",
                       "power_backup": "పవర్ బ్యాకప్", "cctv": "సీసీటీవీ", "warden": "వార్డెన్",
                       "parking": "పార్కింగ్", "lift": "లిఫ్ట్", "attached_bathroom": "అటాచ్డ్ బాత్రూమ్",
                       "ro_water": "ఆర్వో వాటర్"},
    },
    "hi-IN": {
        "disclose": "नमस्ते, यह Tenent की ओर से एक ऑटोमेटेड कॉल है, और यह कॉल रिकॉर्ड हो रही है। Tenent हॉस्टल को "
                    "मुफ़्त में लिस्ट करने वाली वेबसाइट है। क्या यह {pg} है?",
        "disclose_noname": "नमस्ते, यह Tenent की ओर से एक ऑटोमेटेड कॉल है, और यह कॉल रिकॉर्ड हो रही है। Tenent "
                           "हॉस्टल को मुफ़्त में लिस्ट करने वाली वेबसाइट है। क्या आप पीजी या हॉस्टल चलाते हैं?",
        "role": "क्या आप मालिक हैं या मैनेजर?",
        "referral": "क्या आप मालिक का फ़ोन नंबर बता सकते हैं?",
        "referral_confirm": "मालिक का नंबर {digits} है, सही है?",
        "close_referral": "धन्यवाद, हम मालिक को कॉल करेंगे। आपका दिन शुभ हो!",
        "close_no_referral": "कोई बात नहीं, आपके समय के लिए धन्यवाद।",
        "permission": "क्या मैं आपके पीजी को Tenent पर मुफ़्त में लिस्ट करने के लिए 3 मिनट ले सकती हूँ? स्टूडेंट्स "
                      "आपको सीधे कॉल करेंगे, कोई कमीशन नहीं।",
        "pg_name": "आपके पीजी का नाम क्या है?",
        "gender": "यह लड़कों के लिए है, लड़कियों के लिए, या को-लिविंग?",
        "room_types": "आपके पास कौन से रूम टाइप हैं? जैसे सिंगल, टू शेयरिंग, थ्री शेयरिंग।",
        "room_price": "{room} का एक व्यक्ति का महीने का किराया कितना है?",
        "price_confirm": "माफ़ कीजिए, {room} का महीने का किराया {price} रुपये है?",
        "room_total": "{room} में कुल कितने बेड हैं?",
        "room_free": "{room} में अभी कितने बेड खाली हैं?",
        "food": "क्या आप खाना देते हैं?",
        "meals": "किस समय का? नाश्ता, लंच, डिनर?",
        "food_type": "खाना वेज है, नॉन वेज, या दोनों?",
        "amenities": "इनमें से क्या-क्या है: {list}?",
        "deposit": "सिक्योरिटी डिपॉजिट कितना है?",
        "gate": "रात को गेट कितने बजे बंद होता है?",
        "area": "आपका पीजी किस मेट्रो स्टेशन या कॉलेज के पास है?",
        "name": "क्या मैं आपका नाम जान सकती हूँ?",
        "readback": "एक बार पढ़कर सुनाती हूँ। {summary}। क्या सब सही है?",
        "fix": "माफ़ कीजिए। क्या गलत है: किराया, बेड, खाना, डिपॉजिट, या गेट का समय?",
        "consent_listing": "क्या हम {pg} को इसी फ़ोन नंबर के साथ Tenent पर पब्लिक लिस्ट कर सकते हैं, ताकि स्टूडेंट्स "
                           "आपको कॉल करें?",
        "consent_refresh": "क्या हम खाली बेड अपडेट करने के लिए हर 15 दिन में कॉल कर सकते हैं?",
        "consent_whatsapp": "क्या हम फ़ोटो जोड़ने के लिए व्हाट्सऐप या एसएमएस पर लिंक भेज सकते हैं?",
        "close_ok": "धन्यवाद! आपको फ़ोटो जोड़ने के लिए टेलीग्राम लिंक के साथ एसएमएस या व्हाट्सऐप मिलेगा। फ़ोटो और "
                    "एक छोटी जाँच के बाद आपकी लिस्टिंग लाइव होगी।",
        "close_ok_nolink": "धन्यवाद! जाँच के बाद आपकी लिस्टिंग लाइव होगी। फ़ोटो के लिए टेलीग्राम पर Tenent पार्टनर "
                           "बॉट खोलें।",
        "close_declined": "कोई बात नहीं, आपके समय के लिए धन्यवाद। आपका दिन शुभ हो!",
        "close_no_listing": "ठीक है, हम लिस्ट नहीं करेंगे। आपके समय के लिए धन्यवाद।",
        "close_already": "बहुत बढ़िया, आप पहले से हमारे साथ हैं। धन्यवाद!",
        "close_wrong": "परेशानी के लिए माफ़ कीजिए। आपका दिन शुभ हो!",
        "close_unconfirmed": "कोई बात नहीं, हम फिर संपर्क करेंगे। धन्यवाद!",
        "gender_words": {"Boys": "लड़कों का पीजी", "Girls": "लड़कियों का पीजी", "Co-living": "को-लिविंग"},
        "sorry_number": "माफ़ कीजिए, संख्या ठीक से सुनाई नहीं दी। कृपया वह संख्या अंग्रेज़ी में धीरे से बताइए। ",
        "room_item": "{room} किराया {price} रुपये, कुल {total} बेड, {free} खाली",
        "room_item_full": "{room} किराया {price} रुपये, कुल {total} बेड, फुल",
        "food_yes": "खाना {items}",
        "food_no": "खाना नहीं",
        "deposit_item": "डिपॉजिट {deposit} रुपये",
        "gate_item": "गेट बंद होने का समय {time}",
        "amen_item": "{list} उपलब्ध",
        "join": ", ",
        "meal_words": {"Breakfast": "नाश्ता", "Lunch": "लंच", "Dinner": "डिनर"},
        "type_words": {"Veg": "वेज", "Non-Veg": "नॉन वेज", "Egg": "एग"},
        "amen_words": {"ac": "एसी", "wifi": "वाईफाई", "hot_water": "गर्म पानी", "washing_machine": "वॉशिंग मशीन",
                       "power_backup": "पावर बैकअप", "cctv": "सीसीटीवी", "warden": "वार्डन", "parking": "पार्किंग",
                       "lift": "लिफ्ट", "attached_bathroom": "अटैच बाथरूम", "ro_water": "आरओ पानी"},
    },
}

# what the LLM fallback is asked to return per step
LLM_FIELDS = {
    Step.GENDER: '"value": "Boys" | "Girls" | "Co-living" | null',
    Step.ROOM_TYPES: '"value": list of sharing numbers, 1 = single, 0 = dormitory, e.g. [1, 2, 3], or null',
    Step.ROOM_PRICE: '"value": monthly rent in rupees as an integer, or null',
    Step.PRICE_CONFIRM: '"value": the corrected monthly rent in rupees if the owner gave one, else null',
    Step.ROOM_TOTAL: '"value": total number of beds as an integer, or null',
    Step.ROOM_FREE: '"value": number of free beds now as an integer (0 if full), or null',
    Step.MEALS: '"value": list from ["Breakfast", "Lunch", "Dinner"], or null',
    Step.FOOD_TYPE: '"value": list from ["Veg", "Non-Veg", "Egg"], or null',
    Step.AMENITIES: '"value": list of amenity keys the owner HAS (from {keys}), or null',
    Step.DEPOSIT: '"value": security deposit in rupees as an integer (0 if none), or null',
    Step.GATE: '"value": gate closing time like "10:30 PM" or "No restriction", or null',
}


class OnboardingSession:
    def __init__(self, ctx: OnboardingContext, llm):
        if ctx.language not in T:
            raise ValueError(f"unsupported language {ctx.language}")
        self.ctx = ctx
        self.llm = llm
        self.t = T[ctx.language]
        self.data = OnboardingData(pg_name=ctx.pg_name)
        self.outcome = OnboardingOutcome()
        self.amenity_keys = [k for k, _ in ctx.amenities if k in DEFAULT_AMENITIES] or DEFAULT_AMENITIES
        self.step: Step = Step.DISCLOSE
        self.room_idx = 0
        self.queue: list[tuple[Step, int]] = []
        self._reasks: dict[tuple[Step, int], int] = {}
        self._fixes = 0
        self._turns = 0
        self._last_question = ""
        self._last_llm_intent: str | None = None
        self._interrupts = 0
        self._last_kind: str | None = None
        self._streak = 0  # how many turns in a row the same interruption came up
        self._waiting = False
        self._started = time.time()

    # ------------------------------------------------------------------ speaking
    def _say(self, text: str, is_question: bool = True) -> str:
        if is_question:
            self._last_question = text
        self.outcome.transcript.append({"role": "caller", "text": text, "state": self.step.value,
                                        "ts": round(time.time() - self._started, 2)})
        return text

    def _room_name(self, i: int) -> str:
        return spoken_label(self.data.rooms[i].label, self.ctx.language)

    def _amenity_name(self, key: str) -> str:
        labels = dict(self.ctx.amenities)
        return self.t["amen_words"].get(key) or labels.get(key) or key.replace("_", " ").title().replace("Ac", "AC")

    def _question(self, step: Step, i: int = 0) -> str:
        t = self.t
        pg = self.data.pg_name or ""
        if step == Step.DISCLOSE:
            return t["disclose"].format(pg=pg) if pg else t["disclose_noname"]
        if step in (Step.ROOM_PRICE, Step.ROOM_TOTAL, Step.ROOM_FREE):
            return t[step.value.lower()].format(room=self._room_name(i))
        if step == Step.PRICE_CONFIRM:
            return t["price_confirm"].format(room=self._room_name(i), price=self.data.rooms[i].price)
        if step == Step.REFERRAL_CONFIRM:
            d = self.data.referred_phone[3:]
            return t["referral_confirm"].format(digits=f"{d[:5]} {d[5:]}")
        if step == Step.AMENITIES:
            return t["amenities"].format(list=t["join"].join(self._amenity_name(k) for k in self.amenity_keys))
        if step == Step.READBACK:
            return t["readback"].format(summary=self._summary())
        if step == Step.CONSENT_LISTING:
            return t["consent_listing"].format(pg=pg or "PG")
        return t[step.value.lower()]

    def _summary(self) -> str:
        t, d = self.t, self.data
        parts = [t["gender_words"].get(d.gender or "", d.gender or "")]
        for i, r in enumerate(d.rooms):
            key = "room_item_full" if r.free_beds == 0 else "room_item"
            parts.append(t[key].format(room=self._room_name(i), price=r.price, total=r.total_beds, free=r.free_beds))
        if d.food_available:
            items = [t["meal_words"][m] for m in d.meals] + [t["type_words"][x] for x in d.food_type]
            parts.append(t["food_yes"].format(items=" ".join(items)).strip())
        elif d.food_available is False:
            parts.append(t["food_no"])
        if d.amenities:
            parts.append(t["amen_item"].format(list=t["join"].join(self._amenity_name(k) for k in d.amenities)))
        if d.deposit is not None:
            parts.append(t["deposit_item"].format(deposit=d.deposit))
        if d.entry_time:
            parts.append(t["gate_item"].format(time=d.entry_time))
        return t["join"].join(p for p in parts if p)

    # ------------------------------------------------------------------ flow
    def opening(self) -> str:
        return self._say(self._question(Step.DISCLOSE))

    def _ask(self, step: Step, i: int = 0, prefix: str = "") -> str:
        self.step, self.room_idx = step, i
        return self._say(prefix + self._question(step, i))

    def _advance(self) -> str:
        if not self.queue:
            return self._ask(Step.READBACK)
        step, i = self.queue.pop(0)
        return self._ask(step, i)

    def _finish(self, status: str, key: str) -> str:
        return self._finish_text(status, self.t[key] if key in self.t else REFRESH_TEMPLATES[self.ctx.language][key])

    def _finish_text(self, status: str, text: str) -> str:
        self.step = Step.DONE
        self.outcome.status = status
        return self._say(text)

    def _repeat_question(self, prefix: str = "") -> str:
        """Ask the pending question again without counting it as a miss."""
        question = self._question(self.step, self.room_idx)
        text = self._say(prefix + question)
        self._last_question = question  # the listener sees the question, not our answer in front of it
        return text

    def _interrupt(self, kind: str, extra: str | None) -> str | None:
        self._streak = self._streak + 1 if self._last_kind == kind else 0
        again = self._streak % 2 == 1  # alternate the wording: never the same line 3 times in a row
        self._last_kind = kind
        say = lambda k: interrupts.reply(k, self.ctx.language, "onboarding", again)  # noqa: E731
        if kind == "hostile":
            self.outcome.notes.append("hostile")
            return self._finish_text("opted_out", say("hostile"))
        if kind == "closed":
            self.outcome.notes.append("not_running")
            return self._finish_text("not_running", say("closed"))
        if kind == "human":
            self.outcome.notes.append("wants_human")
            return self._finish_text("callback", say("human"))
        self._interrupts += 1
        if self._interrupts > interrupts.MAX_INTERRUPTS:
            return self._finish("unconfirmed", "close_unconfirmed")
        if kind == "language":
            self.outcome.notes.append(f"language_switch:{self.ctx.language}->{extra}")
            self.ctx.language = extra
            self.t = T[extra]
            return self._repeat_question(say("language"))
        if kind == "wait":
            self._waiting = True
            return self._say(say("wait"), is_question=False)
        if kind in ("repeat", "off_topic"):
            return self._repeat_question(say(kind))
        return None  # who / source / robot / cost / scam: answered together with the step's answer

    def _reask(self) -> str:
        key = (self.step, self.room_idx)
        self._reasks[key] = self._reasks.get(key, 0) + 1
        if self._reasks[key] > MAX_REASKS_PER_STEP:
            if self.step in REQUIRED:
                return self._finish("unconfirmed", "close_unconfirmed")
            self.outcome.notes.append(f"skipped:{self.step.value}")
            if self.step in (Step.CONSENT_REFRESH, Step.CONSENT_WHATSAPP):
                return self._advance_consent()  # unclear = no consent
            return self._advance()
        numeric = self.step in (Step.ROOM_PRICE, Step.ROOM_TOTAL, Step.ROOM_FREE, Step.DEPOSIT, Step.PRICE_CONFIRM)
        if numeric and self._reasks[key] == MAX_REASKS_PER_STEP:  # 2nd miss on a number: ask for English digits
            return self._ask(self.step, self.room_idx, prefix=self.t["sorry_number"])
        return self._ask(self.step, self.room_idx, prefix=REFRESH_TEMPLATES[self.ctx.language]["sorry"])

    def hangup(self) -> None:
        if self.step != Step.DONE:
            self.outcome.notes.append(f"hangup_at:{self.step.value}")
            self.step = Step.DONE
            self.outcome.status = "dropped"

    @property
    def done(self) -> bool:
        return self.step == Step.DONE

    # ------------------------------------------------------------------ LLM fallback
    async def _llm(self, raw: str, normalized: str) -> tuple[str, object]:
        spec = LLM_FIELDS.get(self.step, '"value": null')
        if self.step == Step.AMENITIES:
            spec = spec.replace("{keys}", ", ".join(self.amenity_keys))
        system = ("You are the listening module of a phone agent onboarding a PG/hostel in India. The owner may speak "
                  "Telugu, Hindi, English or a mix; number words were already turned into digits. Return ONLY JSON: "
                  '{"intent": "answer"|"yes"|"no"|"busy"|"opt_out"|"question"|"off_topic"|"unclear", ' + spec +
                  "}. Never guess: use null when the owner did not clearly say it. A question about the call or "
                  "Tenent -> question. Talk unrelated to the PG (cricket, loans, jokes, personal questions) -> "
                  "off_topic.")
        user = f'The agent asked: "{self._last_question}"\nThe owner replied: "{normalized}"'
        try:
            parsed, res = await self.llm.chat_json([{"role": "system", "content": system},
                                                    {"role": "user", "content": user}], max_tokens=150)
        except LLMError as exc:
            self.outcome.notes.append(f"llm_failed:{self.step.value}:{str(exc)[:80]}")
            return "unclear", None
        self.outcome.llm_calls.append({"provider": res.provider, "model": res.model, "latency_ms": res.latency_ms,
                                       "step": self.step.value})
        self._last_llm_intent = str(parsed.get("intent") or "unclear")
        if self._last_llm_intent in ("question", "off_topic") and talks_about_rooms(raw):
            self._last_llm_intent = "unclear"  # about beds / rooms: a misheard answer, not small talk
        return self._last_llm_intent, parsed.get("value")

    async def _value(self, raw: str, normalized: str, rule_value, kind: type):
        """Rule result if any, else the LLM's (validated to `kind`)."""
        if rule_value not in (None, [], ""):
            return rule_value
        intent, value = await self._llm(raw, normalized)
        if value is None or isinstance(value, bool):
            return None
        try:
            if kind is int:
                return int(value)
            if kind is list:
                return list(value) if isinstance(value, list) else None
            return str(value)
        except (TypeError, ValueError):
            return None

    # ------------------------------------------------------------------ main
    async def handle(self, owner_text: str) -> str:
        if self.done:
            raise RuntimeError("call already finished")
        normalized = normalize_numbers(owner_text, self.ctx.language)
        self.outcome.transcript.append({"role": "owner", "text": owner_text, "normalized": normalized,
                                        "state": self.step.value, "ts": round(time.time() - self._started, 2)})
        self._turns += 1
        if self._turns > MAX_TURNS:
            return self._finish("unconfirmed", "close_unconfirmed")

        intent = detect_intent_keywords(owner_text)
        if intent == "opt_out":
            return self._finish("opted_out", "opt_out")
        if lx.find_any(owner_text, lx.ALREADY_LISTED):
            return self._finish("already_listed", "close_already")
        if self.step in (EARLY | {Step.DISCLOSE}) and lx.find_any(owner_text, lx.NOT_INTERESTED):
            return self._finish("declined", "close_declined")
        if self.step in EARLY:
            if lx.find_any(owner_text, lx.WRONG_NUMBER):
                return self._finish("wrong_number", "close_wrong")
            if intent == "busy":
                return self._finish("callback", "busy")
        if owner_text.strip() in ("", "..."):  # silence: ask again, never guess from nothing
            self._last_kind = None
            return self._reask()
        info = None
        last_kind, self._last_kind = self._last_kind, None
        hit = interrupts.detect(owner_text, self.ctx.language, normalized=normalized,
                                free_text=self.step in (Step.PG_NAME, Step.AREA, Step.NAME))
        if hit and hit[0] in interrupts.INFO_KINDS and hit[0] == last_kind:
            hit = None  # the same question twice in a row: more likely an answer we mistook for one
        if hit:
            self._last_kind = last_kind
            self.outcome.transcript[-1]["interrupt"] = hit[0]
            line = self._interrupt(*hit)
            if line is not None:
                return line
            info = interrupts.reply(hit[0], self.ctx.language, "onboarding")
        waiting, self._waiting = self._waiting, False
        if info:  # read the answer only from the part that is not the question ("is this not a fraud?" is no "no")
            answer = interrupts.answer_part(owner_text)
            if not answer:
                return self._repeat_question(info)
            owner_text, normalized = answer, normalize_numbers(answer, self.ctx.language)
            intent = detect_intent_keywords(owner_text)

        self._last_llm_intent = None
        step_before = self.step
        handler = getattr(self, f"_on_{self.step.value.lower()}")
        reply = await handler(owner_text, normalized, intent)
        if reply is None:  # the step could not use the answer
            if intent == "busy":
                return self._finish("callback", "busy")
            if info or waiting:  # we answered their question / they were back from "wait": ask again, no miss
                return self._repeat_question(info or "")
            if self._last_llm_intent in ("question", "off_topic"):
                self._interrupts += 1
                if self._interrupts > interrupts.MAX_INTERRUPTS:
                    return self._finish("unconfirmed", "close_unconfirmed")
                self._streak = self._streak + 1 if last_kind == "off_topic" else 0
                again = self._streak % 2 == 1
                self._last_kind = "off_topic"
                return self._repeat_question(interrupts.reply("off_topic", self.ctx.language, "onboarding", again))
            return self._reask()
        if info and step_before in (Step.PG_NAME, Step.AREA, Step.NAME):
            pass  # free-text answers keep the words; no need to prefix
        elif info:  # "Yes, who is this?": answer the question, then carry on
            reply = info + reply
            self.outcome.transcript[-1]["text"] = reply
            # _last_question stays the bare question for the listener
        return reply

    # ------------------------------------------------------------------ step handlers
    # Each returns the next caller line, or None when it could not use the answer.
    async def _yes_no(self, raw: str, normalized: str, intent: str | None, llm_no_ok: bool = True) -> str | None:
        if intent in ("yes", "no"):
            return intent
        if lx.find_any(raw, ["undi", "ఉంది", "ఉన్నాయి", "unnai", "है", "हैं", "hai", "we do", "we have", "provide"]):
            return "yes"
        fuzzy = fuzzy_yes_no(raw)
        if fuzzy:
            self.outcome.notes.append(f"fuzzy_{fuzzy}:{raw[:30]}")
            return fuzzy
        llm_intent, _ = await self._llm(raw, normalized)
        if llm_intent == "no" and not llm_no_ok:
            return None  # an LLM guess alone may not end the call
        return llm_intent if llm_intent in ("yes", "no") else None

    async def _on_disclose(self, raw, normalized, intent):
        if lx.find_any(raw, lx.OWNER + lx.MANAGER):  # "yes, I'm the owner" answers two questions at once
            return await self._on_role(raw, normalized, intent)
        yn = await self._yes_no(raw, normalized, intent, llm_no_ok=False)
        if yn == "yes":
            return self._ask(Step.ROLE)
        if yn == "no":
            return self._finish("wrong_number", "close_wrong")
        return None

    async def _on_role(self, raw, normalized, intent):
        phone = parse_phone_in(normalized)
        not_owner = bool(re.search(r"not (?:the )?owner|ఓనర్ కాదు|मालिक नहीं", raw, re.IGNORECASE))
        if lx.find_any(raw, lx.MANAGER) and (not_owner or not lx.find_any(raw, ["not", "కాదు", "नहीं"])):
            self.data.role = "manager"
            return self._ask(Step.PERMISSION)
        if lx.find_any(raw, lx.OWNER) and not lx.find_any(raw, ["not", "కాదు", "नहीं", "नही"]):
            self.data.role = "owner"
            return self._ask(Step.PERMISSION)
        if intent == "yes":
            self.data.role = "owner"
            return self._ask(Step.PERMISSION)
        if intent == "no" or lx.find_any(raw, lx.NOT_ROLE) or phone:
            if phone:
                self.data.referred_phone = phone
                return self._ask(Step.REFERRAL_CONFIRM)
            return self._ask(Step.REFERRAL)
        return None

    async def _on_referral(self, raw, normalized, intent):
        phone = parse_phone_in(normalized)
        if phone:
            self.data.referred_phone = phone
            return self._ask(Step.REFERRAL_CONFIRM)
        if intent == "no":
            return self._finish("not_owner", "close_no_referral")
        return None

    async def _on_referral_confirm(self, raw, normalized, intent):
        phone = parse_phone_in(normalized)
        if phone and phone != self.data.referred_phone:
            self.data.referred_phone = phone
            return self._ask(Step.REFERRAL_CONFIRM)
        if intent == "yes":
            self.outcome.notes.append("referred_phone_given_by_person_on_call")
            return self._finish("not_owner", "close_referral")
        if intent == "no":
            self.data.referred_phone = None
            return self._ask(Step.REFERRAL)
        return None

    async def _on_permission(self, raw, normalized, intent):
        yn = await self._yes_no(raw, normalized, intent, llm_no_ok=False)
        if yn == "no":
            return self._finish("declined", "close_declined")
        if yn != "yes":
            return None
        self.queue = ([(Step.PG_NAME, 0)] if not self.data.pg_name else []) + [(Step.GENDER, 0), (Step.ROOM_TYPES, 0)]
        self.queue += [(Step.FOOD, 0), (Step.AMENITIES, 0), (Step.DEPOSIT, 0), (Step.GATE, 0), (Step.AREA, 0)]
        self.queue += [(Step.NAME, 0)]
        return self._advance()

    async def _on_pg_name(self, raw, normalized, intent):
        name = lx.clean_name(raw, max_words=6)
        if len(name) < 2:
            return None
        self.data.pg_name = name
        return self._advance()

    async def _on_gender(self, raw, normalized, intent):
        g = await self._value(raw, normalized, lx.gender_of(raw), str)
        if g not in ("Boys", "Girls", "Co-living"):
            return None
        self.data.gender = g
        return self._advance()

    async def _on_room_types(self, raw, normalized, intent):
        types = await self._value(raw, normalized, lx.room_types(normalized), list)
        try:
            types = sorted({min(int(x), 5) for x in types or [] if 0 <= int(x) <= 12})
        except (TypeError, ValueError):
            types = []
        if not types:
            return None
        self.data.rooms = [Room(s) for s in types]
        steps = [(st, i) for i in range(len(types)) for st in (Step.ROOM_PRICE, Step.ROOM_TOTAL, Step.ROOM_FREE)]
        self.queue = steps + self.queue
        return self._advance()

    async def _on_room_price(self, raw, normalized, intent):
        price = await self._value(raw, normalized, parse_amount(normalized), int)
        if price is None or price <= 0:
            return None
        room = self.data.rooms[self.room_idx]
        room.price = price
        if not PLAUSIBLE_RENT[0] <= price <= PLAUSIBLE_RENT[1] and not room.price_checked:
            room.price_checked = True
            return self._ask(Step.PRICE_CONFIRM, self.room_idx)
        return self._advance()

    async def _on_price_confirm(self, raw, normalized, intent):
        room = self.data.rooms[self.room_idx]
        new = parse_amount(normalized)
        if new and new != room.price:
            room.price = new
            if PLAUSIBLE_RENT[0] <= new <= PLAUSIBLE_RENT[1]:
                return self._advance()
            return self._ask(Step.PRICE_CONFIRM, self.room_idx)
        if intent == "yes":
            self.outcome.notes.append(f"implausible_rent_confirmed:{room.label}={room.price}")
            return self._advance()
        if intent == "no":
            return self._ask(Step.ROOM_PRICE, self.room_idx)
        return None

    @staticmethod
    def _count(normalized: str) -> int | None:
        from app.core.numbers import _HUNDRED, _SHARING, _THOUSAND
        cleaned = re.sub(rf"(?<!\d)\d+\s*[.\-]?\s*{_SHARING}", " ", normalized, flags=re.IGNORECASE)
        if re.search(rf"{_HUNDRED}|{_THOUSAND}", cleaned, re.IGNORECASE):  # "9 hundred 99" is 999, not 9
            return parse_amount(cleaned)
        return first_int(cleaned)

    async def _on_room_total(self, raw, normalized, intent):
        n = await self._value(raw, normalized, self._count(normalized), int)
        if n is None or n < 1:
            return None
        self.data.rooms[self.room_idx].total_beds = n
        return self._advance()

    async def _on_room_free(self, raw, normalized, intent):
        n = await self._value(raw, normalized, self._count(normalized), int)
        if n is None or n < 0:
            return None
        room = self.data.rooms[self.room_idx]
        if room.total_beds is not None and n > room.total_beds and (Step.ROOM_FREE, self.room_idx) not in self._reasks:
            return None  # "5 free of 3"? ask once more
        room.free_beds = n
        return self._advance()

    async def _on_food(self, raw, normalized, intent):
        meals, types = lx.meals_of(normalized), lx.food_types_of(raw)
        yn = "yes" if (meals or types) and intent != "no" else await self._yes_no(raw, normalized, intent)
        if yn == "no":
            self.data.food_available = False
            return self._advance()
        if yn != "yes":
            return None
        self.data.food_available = True
        self.data.meals, self.data.food_type = meals, types
        extra = ([] if meals else [(Step.MEALS, 0)]) + ([] if types else [(Step.FOOD_TYPE, 0)])
        self.queue = extra + self.queue
        return self._advance()

    async def _on_meals(self, raw, normalized, intent):
        meals = await self._value(raw, normalized, lx.meals_of(normalized), list)
        meals = [m for m in (meals or []) if m in lx.MEALS]
        if not meals:
            return None
        self.data.meals = meals
        if not self.data.food_type:
            self.data.food_type = lx.food_types_of(raw)
            if self.data.food_type:
                self.queue = [q for q in self.queue if q[0] != Step.FOOD_TYPE]
        return self._advance()

    async def _on_food_type(self, raw, normalized, intent):
        types = await self._value(raw, normalized, lx.food_types_of(raw), list)
        types = [x for x in (types or []) if x in ("Veg", "Non-Veg", "Egg")]
        if not types:
            return None
        self.data.food_type = types
        return self._advance()

    async def _on_amenities(self, raw, normalized, intent):
        have, nope = lx.amenities_of(raw, self.amenity_keys)
        if not have and not nope:
            if intent == "no" or lx.find_any(raw, ["nothing", "none", "ఏమీ లేవు", "ఏమీ లేదు", "कुछ नहीं"]):
                self.data.amenities = []
                return self._advance()
            value = await self._value(raw, normalized, None, list)
            have = [k for k in (value or []) if k in self.amenity_keys]
            if not have:
                return None
        self.data.amenities = have
        return self._advance()

    async def _on_deposit(self, raw, normalized, intent):
        if lx.find_any(raw, lx.NO_DEPOSIT) or (intent == "no" and not parse_amount(normalized)):
            self.data.deposit = 0
        elif lx.find_any(normalized, lx.ONE_MONTH) and self.data.rooms:
            self.data.deposit = min(r.price for r in self.data.rooms if r.price) if any(r.price for r in self.data.rooms) else None
            self.outcome.notes.append("deposit_one_month_rent")
        else:
            self.data.deposit = await self._value(raw, normalized, parse_amount(normalized), int)
        if self.data.deposit is None:
            return None
        return self._advance()

    async def _on_gate(self, raw, normalized, intent):
        value = await self._value(raw, normalized, parse_time(normalized), str)
        if not value:
            return None
        self.data.entry_time = value
        return self._advance()

    async def _on_area(self, raw, normalized, intent):
        text = raw.strip().strip(".!?।")
        if len(text) < 3:
            return None
        self.data.area_text = text[:200]
        return self._advance()

    async def _on_name(self, raw, normalized, intent):
        name = lx.clean_name(raw, person=True)
        if len(name) < 2:
            return None
        self.data.owner_name = name
        return self._advance()

    async def _on_readback(self, raw, normalized, intent):
        if intent == "yes" and not any(ch.isdigit() for ch in normalized):
            self.outcome.readback_confirmed = True
            self.queue = [(Step.CONSENT_REFRESH, 0), (Step.CONSENT_WHATSAPP, 0)]
            return self._ask(Step.CONSENT_LISTING)
        if intent == "no" or normalized != raw or any(ch.isdigit() for ch in normalized):
            fixed = self._fix_target(raw, normalized)
            if fixed:
                return fixed
            return self._ask(Step.FIX)
        return None

    async def _on_fix(self, raw, normalized, intent):
        return self._fix_target(raw, normalized)

    def _fix_target(self, raw: str, normalized: str) -> str | None:
        """Work out which detail was wrong, ask it again, then read everything back again."""
        self._fixes += 1
        if self._fixes > 3:
            return self._finish("unconfirmed", "close_unconfirmed")
        steps: list[tuple[Step, int]] = []
        refs = set(lx.room_types(normalized)) if re.search(r"sharing|షేరింగ్|शेयरिंग|single|సింగిల్|सिंगल", normalized,
                                                             re.IGNORECASE) else set()
        for i, room in enumerate(self.data.rooms):
            if room.sharing in refs:
                steps += [(Step.ROOM_PRICE, i), (Step.ROOM_TOTAL, i), (Step.ROOM_FREE, i)]
        rent_words = ["rent", "price", "అద్దె", "రెంట్", "किराया", "रेंट"]
        bed_words = ["beds", "bed", "బెడ్లు", "బెడ్", "बेड"]
        if not steps and lx.find_any(raw, rent_words):
            steps = [(Step.ROOM_PRICE, i) for i in range(len(self.data.rooms))]
        if not steps and lx.find_any(raw, bed_words):
            steps = [(st, i) for i in range(len(self.data.rooms)) for st in (Step.ROOM_TOTAL, Step.ROOM_FREE)]
        if lx.find_any(raw, ["deposit", "డిపాజిట్", "डिपॉजिट"]):
            steps.append((Step.DEPOSIT, 0))
        if lx.find_any(raw, ["gate", "time", "గేట్", "టైమ్", "गेट", "समय"]):
            steps.append((Step.GATE, 0))
        if lx.find_any(raw, ["food", "meals", "భోజనం", "ఫుడ్", "खाना"]):
            steps.append((Step.FOOD, 0))
        if lx.find_any(raw, ["boys", "girls", "gender", "బాయ్స్", "గర్ల్స్", "लड़के", "लड़कियां"]):
            steps.append((Step.GENDER, 0))
        if lx.find_any(raw, ["amenities", "facilities", "సౌకర్యాలు", "सुविधाएं"]) or \
                lx.amenities_of(raw, self.amenity_keys) != ([], []):
            steps.append((Step.AMENITIES, 0))
        if not steps:
            return None
        for st, i in steps:
            if st == Step.ROOM_PRICE:
                self.data.rooms[i].price_checked = False
            self._reasks.pop((st, i), None)
        self.outcome.notes.append(f"readback_fix:{[s.value + str(i) for s, i in steps]}")
        self.queue = steps[1:]
        return self._ask(*steps[0])

    async def _consent(self, key: str, raw, normalized, intent) -> str | None:
        yn = await self._yes_no(raw, normalized, intent)
        if yn not in ("yes", "no"):
            return None
        self.data.consent[key] = yn == "yes"
        if yn == "yes":
            self.data.consent_turns[key] = len(self.outcome.transcript) - 1
        return yn

    async def _on_consent_listing(self, raw, normalized, intent):
        yn = await self._consent("listing", raw, normalized, intent)
        if yn == "no":
            return self._finish("declined", "close_no_listing")
        return None if yn is None else self._advance_consent()

    async def _on_consent_refresh(self, raw, normalized, intent):
        yn = await self._consent("refresh_calls", raw, normalized, intent)
        return None if yn is None else self._advance_consent()

    async def _on_consent_whatsapp(self, raw, normalized, intent):
        yn = await self._consent("whatsapp_sms", raw, normalized, intent)
        return None if yn is None else self._advance_consent()

    def _advance_consent(self) -> str:
        if self.queue:
            step, i = self.queue.pop(0)
            return self._ask(step, i)
        return self._finish("completed", "close_ok" if self.data.consent["whatsapp_sms"] else "close_ok_nolink")

    def result(self) -> dict:
        d = asdict(self.data)
        for r, room in zip(d["rooms"], self.data.rooms):
            r["label"] = room.label
            r.pop("price_checked", None)
        return d
