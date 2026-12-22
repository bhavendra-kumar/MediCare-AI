from app.utils.language_utils import SUPPORTED_LANGUAGES, normalize_language

EMERGENCY_KEYWORDS = {
    "en": [
        "chest pain", "breathing difficulty", "shortness of breath", "can't breathe",
        "cannot breathe", "stroke", "heart attack", "unconscious", "passed out",
        "heavy bleeding", "suicidal", "kill myself", "overdose", "seizure", "choking",
        "chati mein dard", "seene mein dard", "saans nahi", "gundepotu", "chhati lo noppi",
        "oopiri adatam ledu", "nenju vali", "moochu thinaral", "chati dukhte",
    ],
    "hi": [
        "सीने में दर्द", "सांस लेने में कठिनाई", "सांस नहीं आ रही", "दौरा",
        "दिल का दौरा", "बेहोश", "भारी रक्तस्राव", "आत्महत्या",
    ],
    "te": [
        "ఛాతీ నొప్పి", "శ్వాస తీసుకోవడంలో ఇబ్బంది", "ఊపిరి ఆడటం లేదు",
        "గుండెపోటు", "స్పృహ తప్పడం", "తీవ్ర రక్తస్రావం",
    ],
    "ta": [
        "நெஞ்சு வலி", "மூச்சு திணறல்", "மாரடைப்பு", "மயக்கம்", "அதிக ரத்தப்போக்கு",
    ],
    "ml": [
        "നെഞ്ചുവേദന", "ശ്വാസതടസ്സം", "ഹൃദയാഘാതം", "ബോധക്ഷയം", "അമിത രക്തസ്രാവം",
    ],
    "kn": [
        "ಎದೆ ನೋವು", "ಉಸಿರಾಟದ ತೊಂದರೆ", "ಹೃದಯಾಘಾತ", "ಪ್ರಜ್ಞೆ ತಪ್ಪುವುದು", "ತೀವ್ರ ರಕ್ತಸ್ರಾವ",
    ],
    "bn": [
        "বুকে ব্যথা", "শ্বাসকষ্ট", "হার্ট অ্যাটাক", "অজ্ঞান", "অতিরিক্ত রক্তপাত",
    ],
    "mr": [
        "छातीत दुखणे", "श्वास घेण्यास त्रास", "हृदयविकाराचा झटका", "बेशुद्ध", "जास्त रक्तस्त्राव",
    ],
}

HIGH_RISK_WORDS = [
    "high fever", "severe pain", "persistent vomiting", "blood in stool",
    "blood in urine", "fainting", "dizziness", "bleeding", "बुखार", "तेज दर्द",
    "తీవ్రమైన జ్వరం", "కడుపు నొప్పి",
]

# Precompute immutable per-language tuples at module import so checks avoid
# per-call set unions and leverage CPython's C-level substring search (faster
# than Unicode re.IGNORECASE alternation on non-ASCII Indic text).
_EMERGENCY_KEYWORDS_BY_LANG: dict[str, tuple[str, ...]] = {
    code: tuple(dict.fromkeys((*EMERGENCY_KEYWORDS.get("en", ()), *EMERGENCY_KEYWORDS.get(code, ()))))
    for code in SUPPORTED_LANGUAGES
}
_HIGH_RISK_WORDS_TUPLE: tuple[str, ...] = tuple(HIGH_RISK_WORDS)


def detect_emergency(message: str, lang: str = "en") -> bool:
    if not message:
        return False
    lowered = message.lower()
    code = normalize_language(lang)
    keywords = _EMERGENCY_KEYWORDS_BY_LANG.get(code, _EMERGENCY_KEYWORDS_BY_LANG["en"])
    return any(keyword in lowered for keyword in keywords)


def classify_risk(message: str, lang: str = "en") -> str:
    if not message:
        return "low"
    lowered = message.lower()
    code = normalize_language(lang)
    keywords = _EMERGENCY_KEYWORDS_BY_LANG.get(code, _EMERGENCY_KEYWORDS_BY_LANG["en"])
    if any(keyword in lowered for keyword in keywords):
        return "emergency"
    if any(word in lowered for word in _HIGH_RISK_WORDS_TUPLE):
        return "high"
    return "low"


def get_medical_disclaimer(lang: str = "en") -> str:
    code = normalize_language(lang)
    disclaimers = {
        "en": "Note: This information is for general understanding only and is not a medical diagnosis. Please consult a doctor for personal medical advice.",
        "hi": "नोट: यह जानकारी केवल सामान्य समझ के लिए है, यह कोई चिकित्सीय निदान नहीं है। व्यक्तिगत सलाह के लिए कृपया डॉक्टर से मिलें।",
        "te": "గమనిక: ఈ సమాచారం సాధారణ అవగాహన కోసం మాత్రమే, ఇది వైద్య నిర్ధారణ కాదు. వ్యక్తిగత వైద్య సలహా కోసం దయచేసి డాక్టర్‌ను సంప్రదించండి.",
        "ta": "குறிப்பு: இந்த தகவல் பொதுவான புரிதலுக்காக மட்டுமே, இது மருத்துவ நோய் கண்டறிதல் அல்ல. தனிப்பட்ட ஆலோசனைக்கு மருத்துவரை அணுகவும்.",
        "ml": "കുറിപ്പ്: ഈ വിവരങ്ങൾ പൊതുവായ അറിവിനായി മാത്രമാണ്, ഇത് ഒരു വൈദ്യനിർണയമല്ല. വ്യക്തിഗത ഉപദേശത്തിനായി ദയവായി ഒരു ഡോക്ടറെ കാണുക.",
        "kn": "ಗಮನಿಸಿ: ಈ ಮಾಹಿತಿಯು ಸಾಮಾನ್ಯ ತಿಳುವಳಿಕೆಗಾಗಿ ಮಾತ್ರ, ಇದು ವೈದ್ಯಕೀಯ ರೋಗನಿರ್ಣಯವಲ್ಲ. ವೈಯಕ್ತಿಕ ಸಲಹೆಗಾಗಿ ದಯವಿಟ್ಟು ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ.",
        "bn": "দ্রষ্টব্য: এই তথ্য শুধুমাত্র সাধারণ বোঝার জন্য, এটি কোনো চিকিৎসা নির্ণয় নয়। ব্যক্তিগত পরামর্শের জন্য অনুগ্রহ করে ডাক্তারের সাথে পরামর্শ করুন।",
        "mr": "टीप: ही माहिती केवळ सामान्य समजण्यासाठी आहे, हे वैद्यकीय निदान नाही. वैयक्तिक सल्ल्यासाठी कृपया डॉक्टरांचा सल्ला घ्या.",
    }
    return disclaimers.get(code, disclaimers["en"])


def get_doctor_recommendation(risk_level: str, lang: str = "en") -> str:
    code = normalize_language(lang)
    recommendations = {
        "emergency": {
            "en": "URGENT: These symptoms can be serious. Please seek immediate emergency medical care or call your local emergency number right away.",
            "hi": "तत्काल: ये लक्षण गंभीर हो सकते हैं। कृपया तुरंत आपातकालीन चिकित्सा सहायता लें या नजदीकी अस्पताल जाएं।",
            "te": "అత్యవసరం: ఈ లక్షణాలు తీవ్రమైనవి కావచ్చు. దయచేసి వెంటనే అత్యవసర వైద్య సహాయం తీసుకోండి లేదా సమీప ఆసుపత్రికి వెళ్ళండి.",
            "ta": "அவசரம்: இந்த அறிகுறிகள் தீவிரமாக இருக்கலாம். உடனடியாக அவசர மருத்துவ உதவியை நாடவும் அல்லது அருகிலுள்ள மருத்துவமனைக்குச் செல்லவும்.",
            "ml": "അടിയന്തിരം: ഈ ലക്ഷണങ്ങൾ ഗൗരവമുള്ളതാകാം. ദയവായി ഉടൻ തന്നെ അടിയന്തര വൈദ്യസഹായം തേടുക.",
            "kn": "ತುರ್ತು: ಈ ಲಕ್ಷಣಗಳು ಗಂಭೀರವಾಗಿರಬಹುದು. ದಯವಿಟ್ಟು ತಕ್ಷಣವೇ ತುರ್ತು ವೈದ್ಯಕೀಯ ಸಹಾಯವನ್ನು ಪಡೆಯಿರಿ.",
            "bn": "জরুরি: এই লক্ষণগুলো গুরুতর হতে পারে। অনুগ্রহ করে অবিলম্বে জরুরি চিকিৎসা সহায়তা নিন বা নিকটস্থ হাসপাতালে যান।",
            "mr": "तातडीचे: ही लक्षणे गंभीर असू शकतात. कृपया ताबडतोब आपत्कालीन वैद्यकीय मदत घ्या किंवा जवळच्या रुग्णालयात जा.",
        },
        "high": {
            "en": "Please arrange for a doctor to review these symptoms within 24 hours, or sooner if they worsen.",
            "hi": "कृपया 24 घंटे के भीतर डॉक्टर से इन लक्षणों की जांच करवाएं, या लक्षण बढ़ने पर तुरंत मिलें।",
            "te": "దయచేసి 24 గంటల్లోపు డాక్టర్‌తో ఈ లక్షణాలను చూపించండి, లేదా లక్షణాలు పెరిగితే వెంటనే సంప్రదించండి.",
            "ta": "24 மணி நேரத்திற்குள் மருத்துவரிடம் இந்த அறிகுறிகளைக் காண்பிக்கவும், அறிகுறிகள் அதிகரித்தால் உடனே செல்லவும்.",
            "ml": "24 മണിക്കൂറിനുള്ളിൽ ഒരു ഡോക്ടറെ കണ്ട് ഈ ലക്ഷണങ്ങൾ പരിശോധിക്കുക, കൂടുകയോ ബുദ്ധിമുട്ട് തോന്നുകയോ ചെയ്താൽ ഉടൻ കാണുക.",
            "kn": "ದಯವಿಟ್ಟು 24 ಗಂಟೆಗಳ ಒಳಗೆ ವೈದ್ಯರನ್ನು ಭೇಟಿಯಾಗಿ ಈ ಲಕ್ಷಣಗಳನ್ನು ತೋರಿಸಿ.",
            "bn": "অনুগ্রহ করে ২৪ ঘণ্টার মধ্যে একজন ডাক্তারের সাথে এই লক্ষণগুলো নিয়ে পরামর্শ করুন।",
            "mr": "कृपया २४ तासांच्या आत डॉक्टरांकडून ही लक्षणे तपासून घ्या.",
        },
    }
    if risk_level in recommendations:
        return recommendations[risk_level].get(code, recommendations[risk_level]["en"])
    return ""
