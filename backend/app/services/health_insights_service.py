from typing import Any

from app.database.db import (
    appointments_collection,
    health_scores_collection,
    reports_collection,
    skin_collection,
)
from app.services.dashboard_service import (
    compute_dashboard_from_records,
    fetch_dashboard_records,
)
from app.utils.language_utils import normalize_language

_INSIGHTS_STRINGS: dict[str, dict[str, Any]] = {
    "en": {
        "no_data_status": "No Data Yet",
        "good": "Good",
        "moderate": "Moderate",
        "attention": "Attention Needed",
        "empty_recs": [
            "Upload a recent medical lab report to get a simple, color-coded explanation.",
            "Ask the AI Medical Assistant if you have questions about symptoms or lab terms.",
            "Schedule a routine check-up with a doctor when needed.",
        ],
        "routine_ok": "Your saved records show no flagged abnormalities. Continue routine check-ups with your doctor.",
        "apt_tpl": "Prepare questions for your upcoming appointment with {doctor} on {date}.",
        "skin_tpl": "Skin check ({severity}): {condition} — consider having a dermatologist review this.",
        "report_tpl": "Follow up on report ({filename}): {finding}",
    },
    "hi": {
        "no_data_status": "अभी कोई डेटा नहीं",
        "good": "अच्छा",
        "moderate": "सामान्य / मध्यम",
        "attention": "ध्यान आवश्यक",
        "empty_recs": [
            "सरल और रंग-आधारित व्याख्या पाने के लिए अपनी हाल की लैब रिपोर्ट अपलोड करें।",
            "लक्षणों या रिपोर्ट के शब्दों को समझने के लिए AI सहायक से पूछें।",
            "जरूरत पड़ने पर डॉक्टर से नियमित जांच का समय तय करें।",
        ],
        "routine_ok": "आपके रिकॉर्ड में कोई गंभीर असामान्यता नहीं मिली है। नियमित जांच जारी रखें।",
        "apt_tpl": "{date} को {doctor} के साथ अपनी आगामी अपॉइंटमेंट के लिए प्रश्न तैयार रखें।",
        "skin_tpl": "त्वचा जांच ({severity}): {condition} — त्वचा विशेषज्ञ से सलाह लेने पर विचार करें।",
        "report_tpl": "रिपोर्ट ({filename}) पर ध्यान दें: {finding}",
    },
    "te": {
        "no_data_status": "ఇంకా డేటా లేదు",
        "good": "బాగుంది",
        "moderate": "మధ్యస్థం",
        "attention": "శ్రద్ధ అవసరం",
        "empty_recs": [
            "సులభమైన వివరణ పొందడానికి మీ తాజా వైద్య రిపోర్ట్‌ను అప్‌లోడ్ చేయండి.",
            "లక్షణాలు లేదా రిపోర్ట్ పదాల గురించి సందేహాలు ఉంటే AI సహాయకుడిని అడగండి.",
            "అవసరమైనప్పుడు డాక్టర్‌తో సాధారణ తనిఖీని షెడ్యూల్ చేసుకోండి.",
        ],
        "routine_ok": "మీ రికార్డులలో గుర్తించదగిన అసాధారణతలు లేవు. సాధారణ ఆరోగ్య తనిఖీలను కొనసాగించండి.",
        "apt_tpl": "{date}న {doctor}తో మీ అపాయింట్‌మెంట్ కోసం అడగవలసిన ప్రశ్నలను సిద్ధం చేసుకోండి.",
        "skin_tpl": "చర్మ పరిశీలన ({severity}): {condition} — చర్మ వైద్యుడిని సంప్రదించడం మంచిది.",
        "report_tpl": "రిపోర్ట్ ({filename}) గురించి గమనిక: {finding}",
    },
    "ta": {
        "no_data_status": "தரவு இன்னும் இல்லை",
        "good": "நல்லது",
        "moderate": "மிதமானது",
        "attention": "கவனம் தேவை",
        "empty_recs": [
            "எளிய விளக்கத்தைப் பெற உங்கள் சமீபத்திய மருத்துவ அறிக்கையைப் பதிவேற்றவும்.",
            "அறிகுறிகள் அல்லது அறிக்கை சொற்கள் குறித்து AI உதவியாளரிடம் கேளுங்கள்.",
            "தேவைப்படும்போது மருத்துவருடன் பரிசோதனையை திட்டமிடுங்கள்.",
        ],
        "routine_ok": "உங்கள் பதிவுகளில் முக்கிய அசாதாரணங்கள் இல்லை. வழக்கமான பரிசோதனைகளைத் தொடரவும்.",
        "apt_tpl": "{date} அன்று {doctor} உடனான சந்திப்பிற்கு கேள்விகளைத் தயார் செய்யுங்கள்.",
        "skin_tpl": "தோல் பரிசோதனை ({severity}): {condition} — தோல் மருத்துவரை அணுகுவது நல்லது.",
        "report_tpl": "அறிக்கை ({filename}) குறிப்பு: {finding}",
    },
    "ml": {
        "no_data_status": "ഡാറ്റ ഇതുവരെ ഇല്ല",
        "good": "നല്ലത്",
        "moderate": "മിതമായത്",
        "attention": "ശ്രദ്ധ ആവശ്യമാണ്",
        "empty_recs": [
            "ലളിതമായ വിശദീകരണത്തിനായി നിങ്ങളുടെ പുതിയ ലാബ് റിപ്പോർട്ട് അപ്‌ലോഡ് ചെയ്യുക.",
            "ലക്ഷണങ്ങളെയോ റിപ്പോർട്ടിലെ പദങ്ങളെയോ കുറിച്ച് AI അസിസ്റ്റന്റിനോട് ചോദിക്കുക.",
            "ആവശ്യമുള്ളപ്പോൾ ഡോക്ടറുമായി ഒരു ചെക്കപ്പ് ബുക്ക് ചെയ്യുക.",
        ],
        "routine_ok": "നിങ്ങളുടെ രേഖകളിൽ അസാധാരണമായ കണ്ടെത്തലുകൾ ഇല്ല. പതിവ് പരിശോധനകൾ തുടരുക.",
        "apt_tpl": "{date}-ന് {doctor}-മായുള്ള അപ്പോയിന്റ്‌മെന്റിനായി ചോദ്യങ്ങൾ തയ്യാറാക്കുക.",
        "skin_tpl": "ചർമ്മ പരിശോധന ({severity}): {condition} — ഡെർമറ്റോളജിസ്റ്റിനെ കാണുന്നത് പരിഗണിക്കുക.",
        "report_tpl": "റിപ്പോർട്ട് ({filename}) ശ്രദ്ധിക്കുക: {finding}",
    },
    "kn": {
        "no_data_status": "ಇನ್ನೂ ಡೇಟಾ ಇಲ್ಲ",
        "good": "ಉತ್ತಮ",
        "moderate": "ಮಧ್ಯಮ",
        "attention": "ಗಮನ ಅಗತ್ಯ",
        "empty_recs": [
            "ಸರಳ ವಿವರಣೆಗಾಗಿ ನಿಮ್ಮ ಇತ್ತೀಚಿನ ಲ್ಯಾಬ್ ವರದಿಯನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
            "ಲಕ್ಷಣಗಳು ಅಥವಾ ವರದಿಯ ಪದಗಳ ಬಗ್ಗೆ AI ಸಹಾಯಕರನ್ನು ಕೇಳಿ.",
            "ಅಗತ್ಯವಿದ್ದಾಗ ವೈದ್ಯರೊಂದಿಗೆ ತಪಾಸಣೆಯನ್ನು ನಿಗದಿಪಡಿಸಿ.",
        ],
        "routine_ok": "ನಿಮ್ಮ ದಾಖಲೆಗಳಲ್ಲಿ ಯಾವುದೇ ಅಸಹಜತೆಗಳು ಕಂಡುಬಂದಿಲ್ಲ. ನಿಯಮಿತ ತಪಾಸಣೆ ಮುಂದುವರಿಸಿ.",
        "apt_tpl": "{date} ರಂದು {doctor} ಅವರೊಂದಿಗಿನ ಭೇಟಿಗಾಗಿ ಪ್ರಶ್ನೆಗಳನ್ನು ಸಿದ್ಧಪಡಿಸಿ.",
        "skin_tpl": "ಚರ್ಮದ ತಪಾಸಣೆ ({severity}): {condition} — ಚರ್ಮ ತಜ್ಞರನ್ನು ಭೇಟಿಯಾಗುವುದನ್ನು ಪರಿಗಣಿಸಿ.",
        "report_tpl": "ವರದಿ ({filename}) ಗಮನಿಸಿ: {finding}",
    },
    "bn": {
        "no_data_status": "এখনও কোনো তথ্য নেই",
        "good": "ভালো",
        "moderate": "মাঝারি",
        "attention": "মনোযোগ প্রয়োজন",
        "empty_recs": [
            "সহজ ব্যাখ্যার জন্য আপনার সাম্প্রতিক ল্যাব রিপোর্ট আপলোড করুন।",
            "লক্ষণ বা রিপোর্টের শব্দ বুঝতে AI সহকারীর সাহায্য নিন।",
            "প্রয়োজনে ডাক্তারের সাথে নিয়মিত চেক-আপ নির্ধারণ করুন।",
        ],
        "routine_ok": "আপনার সংরক্ষিত রিপোর্টে কোনো অস্বাভাবিকতা পাওয়া যায়নি। নিয়মিত স্বাস্থ্য পরীক্ষা চালিয়ে যান।",
        "apt_tpl": "{date} তারিখে {doctor}-এর সাথে আপনার অ্যাপয়েন্টমেন্টের জন্য প্রশ্ন প্রস্তুত রাখুন।",
        "skin_tpl": "ত্বক পরীক্ষা ({severity}): {condition} — চর্মরোগ বিশেষজ্ঞের পরামর্শ নেওয়ার কথা ভাবুন।",
        "report_tpl": "রিপোর্ট ({filename}) অনুসরণ করুন: {finding}",
    },
    "mr": {
        "no_data_status": "अद्याप डेटा नाही",
        "good": "चांगले",
        "moderate": "मध्यम",
        "attention": "लक्ष देणे आवश्यक",
        "empty_recs": [
            "सोप्या स्पष्टीकरणासाठी तुमचा अलीकडील लॅब अहवाल अपलोड करा.",
            "लक्षणे किंवा अहवालातील शब्दांबद्दल AI मदतनीसाला विचारा.",
            "गरज असल्यास डॉक्टरांकडे नियमित तपासणीची वेळ घ्या.",
        ],
        "routine_ok": "तुमच्या नोंदींमध्ये कोणतीही असामान्यता आढळली नाही. नियमित तपासणी सुरू ठेवा.",
        "apt_tpl": "{date} रोजी {doctor} यांच्या भेटीसाठी प्रश्न तयार ठेवा.",
        "skin_tpl": "त्वचा तपासणी ({severity}): {condition} — त्वचाविकार तज्ञांचा सल्ला घ्या.",
        "report_tpl": "अहवाल ({filename}) बाबत नोंद: {finding}",
    },
}


def save_health_score(user_id: str, score: int, risk_level: str) -> None:
    data = {
        "user_id": user_id,
        "health_score": score,
        "risk_level": risk_level,
    }
    health_scores_collection.insert_one(data)


def compute_health_insights_from_records(
    reports: list[dict[str, Any]],
    skin_scans: list[dict[str, Any]],
    appointments: list[dict[str, Any]],
    *,
    summary: dict[str, Any] | None = None,
    language: str = "en",
) -> dict[str, Any]:
    """Compute real, user-specific health insights from pre-fetched records."""
    lang_code = normalize_language(language)
    strings = _INSIGHTS_STRINGS.get(lang_code, _INSIGHTS_STRINGS["en"])

    dashboard = summary or compute_dashboard_from_records(reports, skin_scans, appointments)
    score = dashboard["health_score"]

    if dashboard["reports_count"] == 0 and dashboard["skin_analysis_count"] == 0:
        return {
            "score": 0,
            "status": strings["no_data_status"],
            "language": lang_code,
            "recommendations": list(strings["empty_recs"]),
        }

    if score >= 85:
        status = strings["good"]
    elif score >= 70:
        status = strings["moderate"]
    else:
        status = strings["attention"]

    recommendations: list[str] = []

    for rep in reports[:10]:
        structured = rep.get("structured_analysis")
        if isinstance(structured, dict):
            for finding in (structured.get("abnormal_findings") or [])[:2]:
                recommendations.append(
                    strings["report_tpl"].format(
                        filename=rep.get("filename", "report"),
                        finding=finding,
                    )
                )
            for obs in (structured.get("recommendations_next_steps") or structured.get("important_observations") or [])[:1]:
                if obs not in recommendations:
                    recommendations.append(obs)

    for scan in skin_scans[:5]:
        analysis = scan.get("analysis")
        if isinstance(analysis, dict) and analysis.get("severity") in {"Medium", "High"}:
            recommendations.append(
                strings["skin_tpl"].format(
                    severity=analysis.get("severity"),
                    condition=analysis.get("condition", "Skin observation"),
                )
            )

    if appointments:
        next_apt = appointments[0]
        recommendations.append(
            strings["apt_tpl"].format(
                doctor=next_apt.get("doctor", "Doctor"),
                date=next_apt.get("date", ""),
            )
        )

    if not recommendations:
        recommendations.append(strings["routine_ok"])

    return {
        "score": score,
        "status": status,
        "language": lang_code,
        "recommendations": recommendations[:5],
    }


def generate_health_insights(user_id: str, language: str = "en") -> dict[str, Any]:
    """Compute real, user-specific health insights from persisted medical records in user's language."""
    reports, skin_scans, appointments = fetch_dashboard_records(
        user_id,
        reports_col=reports_collection,
        skin_col=skin_collection,
        appointments_col=appointments_collection,
    )
    return compute_health_insights_from_records(
        reports,
        skin_scans,
        appointments,
        language=language,
    )
