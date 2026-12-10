"""Demo fixtures: one listing, one lead and scripted owners in three languages.

Used by the scheduler's --fake-tenent mode, the voice self-tests and the browser
console. Nothing here is real data: the phone numbers are in the unallocated
+91 99999 range and never dialled.
"""
from __future__ import annotations

DEMO_PHONE_REFRESH = "+919999900001"
DEMO_PHONE_LEAD = "+919999900002"


def demo_listing(language: str = "te-IN") -> dict:
    return {"listing_id": "demo-listing-1", "owner_id": "demo-owner-1", "phone_e164": DEMO_PHONE_REFRESH,
            "owner_name": {"te-IN": "రమేష్", "hi-IN": "सुरेश", "en-IN": "Mr. Rao"}[language],
            "title": {"te-IN": "శ్రీ సాయి బాయ్స్ హాస్టల్", "hi-IN": "श्री साई बॉयज़ हॉस्टल",
                      "en-IN": "Sri Sai Boys Hostel"}[language],
            "language_pref": language, "last_confirmed_at": "2026-11-20T10:00:00+05:30",
            "variants": [
                {"variant_id": "v1", "label": "2 Sharing AC", "price": 7500, "stock_count": 3, "total_beds": 10},
                {"variant_id": "v2", "label": "3 Sharing Non-AC", "price": 6000, "stock_count": 1, "total_beds": 12},
            ]}


def demo_lead(language: str = "te-IN") -> dict:
    return {"lead_id": "demo-lead-1", "place_id": "demo-lead-1", "city_slug": "hyderabad", "area_slug": "kphb",
            "area_name": "KPHB", "gender_guess": "boys", "language_guess": language}


DEMO_PG_NAME = {"te-IN": "శ్రీ సాయి బాయ్స్ పీజీ", "hi-IN": "श्री साई बॉयज़ पीजी", "en-IN": "Sri Sai Boys PG"}

REFRESH_OWNER = {
    "te-IN": ["అవును చెప్పండి", "టూ షేరింగ్ లో రెండు బెడ్లు ఖాళీగా ఉన్నాయి, త్రీ షేరింగ్ ఫుల్ అయిపోయింది",
              "అవును కరెక్ట్"],
    "hi-IN": ["हाँ बोलिए", "दो शेयरिंग में एक बेड खाली है, तीन शेयरिंग में तीन बेड खाली हैं",
              "नहीं नहीं, तीन शेयरिंग में दो बेड खाली हैं", "हाँ, अब सही है"],
    "en-IN": ["Yes, go ahead", "Two sharing has four beds free", "Three sharing is full", "Yes, that's correct"],
}

ONBOARDING_OWNER = {
    "en-IN": ["Yes, who is this?", "I am the owner", "OK sure, go ahead", "Boys",
              "We have two sharing and three sharing", "Seven thousand five hundred", "Twenty beds", "Three are free",
              "Six thousand per month", "Thirty", "Full", "Yes, we give food", "Breakfast and dinner",
              "Both veg and non veg", "WiFi, hot water, washing machine and CCTV, no AC", "Five thousand",
              "Ten thirty at night", "Near JNTU metro, KPHB sixth phase", "My name is Ramesh", "Yes, correct",
              "Yes", "Yes please", "OK"],
    "te-IN": ["అవును", "నేను ఓనర్ ని", "సరే చెప్పండి", "బాయ్స్", "టూ షేరింగ్ మరియు త్రీ షేరింగ్",
              "ఏడున్నర వేలు", "ఇరవై బెడ్లు", "మూడు ఖాళీ", "ఆరు వేలు", "ముప్పై", "ఫుల్",
              "అవును భోజనం ఉంది", "టిఫిన్ మరియు డిన్నర్", "వెజ్ మరియు నాన్ వెజ్", "వైఫై, హాట్ వాటర్, ఏసీ లేదు",
              "ఐదు వేలు", "పదిన్నర", "జేఎన్టీయూ మెట్రో దగ్గర", "నా పేరు రమేష్", "అవును కరెక్ట్", "అవును", "అవును", "సరే"],
    "hi-IN": ["हाँ जी", "मैं मालिक हूँ", "ठीक है", "लड़कों के लिए", "दो शेयरिंग और तीन शेयरिंग",
              "साढ़े सात हज़ार", "बीस", "तीन", "छह हज़ार", "तीस", "फुल",
              "हाँ खाना देते हैं", "नाश्ता और डिनर", "सिर्फ वेज", "वाईफाई और गर्म पानी",
              "पांच हज़ार", "साढ़े दस बजे", "जेएनटीयू मेट्रो के पास", "मेरा नाम रमेश है", "हाँ सही है", "हाँ", "हाँ", "हाँ"],
}
