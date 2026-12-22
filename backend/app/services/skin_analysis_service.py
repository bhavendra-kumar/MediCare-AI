from typing import Literal
from pydantic import BaseModel, Field

from app.services.gemini_service import generate_structured_output
from app.services.safety_service import get_medical_disclaimer
from app.utils.image_utils import optimize_image_bytes_for_ai
from app.utils.language_utils import build_language_instruction, normalize_language


class SkinAnalysisResult(BaseModel):
    condition: str = Field(
        description="Short, plain-language label for the observed skin appearance in the target language"
    )
    confidence: float = Field(ge=0.0, le=100.0, description="Model confidence score (0-100)")
    severity: Literal["Low", "Medium", "High"] = Field(
        description="Preliminary visual triage severity (Low, Medium, or High)"
    )
    image_quality_ok: bool = Field(
        default=True,
        description="False if image is too blurry, dark, distant, or unsuitable for reliable visual observation",
    )
    observed_features: str = Field(
        default="",
        description="What is visibly seen in the uploaded image in simple everyday words (or why the image is unclear)",
    )
    possible_indication: str = Field(
        default="",
        description="What this visual pattern might indicate, framed cautiously without diagnosing",
    )
    simple_explanation: str = Field(
        default="",
        description="Everyday explanation of the possible skin concern and why an image alone cannot confirm the cause",
    )
    care_steps: list[str] = Field(
        default_factory=list,
        description="Safe, gentle everyday skin care steps (no prescription drugs)",
    )
    precautions: list[str] = Field(
        default_factory=list,
        description="Practical precautions (e.g., avoid squeezing, scratching, or harsh products)",
    )
    when_to_see_doctor: str = Field(
        default="",
        description="Clear signs indicating when to consult a dermatologist or doctor",
    )
    recommendation: str = Field(
        default="",
        description="Complete, readable summary combining care steps, precautions, and doctor consultation guidance",
    )
    language: str = Field(default="en")


_SKIN_HEADERS: dict[str, dict[str, str]] = {
    "en": {
        "observed": "What we see",
        "indication": "What it might mean",
        "care": "What you can do",
        "precautions": "Precautions",
        "doctor": "When to see a dermatologist",
        "retake": "Image quality note: The photo appears unclear or poorly lit. Please upload a clearer, well-lit close-up photo so we can give better guidance.",
    },
    "hi": {
        "observed": "तस्वीर में क्या दिख रहा है",
        "indication": "इसका संभावित अर्थ",
        "care": "आप क्या कर सकते हैं",
        "precautions": "सावधानियाँ",
        "doctor": "डॉक्टर को कब दिखाएं",
        "retake": "तस्वीर की गुणवत्ता: यह फोटो धुंधली या कम रोशनी में है। बेहतर जानकारी के लिए कृपया साफ और अच्छी रोशनी वाली तस्वीर अपलोड करें।",
    },
    "te": {
        "observed": "ఫోటోలో కనిపిస్తున్నది",
        "indication": "ఇది దేనిని సూచించవచ్చు",
        "care": "మీరు తీసుకోగల జాగ్రత్తలు",
        "precautions": "పాటించాల్సిన జాగ్రత్తలు",
        "doctor": "చర్మ వైద్యుడిని ఎప్పుడు కలవాలి",
        "retake": "ఫోటో స్పష్టత గమనిక: ఈ ఫోటో మసకగా లేదా తక్కువ వెలుతురులో ఉంది. దయచేసి మంచి వెలుతురులో స్పష్టమైన ఫోటోను మళ్లీ అప్‌లోడ్ చేయండి.",
    },
    "ta": {
        "observed": "படத்தில் தெரிவது",
        "indication": "இது எதைக் குறிக்கலாம்",
        "care": "நீங்கள் செய்யக்கூடியவை",
        "precautions": "முன்னெச்சரிக்கைகள்",
        "doctor": "தோல் மருத்துவரை எப்போது பார்க்க வேண்டும்",
        "retake": "படத்தின் தெளிவு: இந்தப் படம் மங்கலாக அல்லது குறைந்த வெளிச்சத்தில் உள்ளது. தெளிவான படத்தை பதிவேற்றவும்.",
    },
    "ml": {
        "observed": "ചിത്രത്തിൽ കാണുന്നത്",
        "indication": "ഇത് എന്തായിരിക്കാം",
        "care": "നിങ്ങൾക്ക് ചെയ്യാവുന്നത്",
        "precautions": "മുൻകരുതലുകൾ",
        "doctor": "ഡോക്ടറെ എപ്പോൾ കാണണം",
        "retake": "ചിത്രത്തിന്റെ വ്യക്തത: ഈ ചിത്രം വ്യക്തമല്ല. ദയവായി നല്ല വെളിച്ചമുള്ള വ്യക്തമായ ചിത്രം അപ്‌ലോഡ് ചെയ്യുക.",
    },
    "kn": {
        "observed": "ಚಿತ್ರದಲ್ಲಿ ಕಾಣುತ್ತಿರುವುದು",
        "indication": "ಇದು ಏನನ್ನು ಸೂಚಿಸಬಹುದು",
        "care": "ನೀವು ಮಾಡಬಹುದಾದ ಆರೈಕೆ",
        "precautions": "ಮುನ್ನೆಚ್ಚರಿಕೆಗಳು",
        "doctor": "ಚರ್ಮ ವೈದ್ಯರನ್ನು ಯಾವಾಗ ಭೇಟಿಯಾಗಬೇಕು",
        "retake": "ಚಿತ್ರದ ಗುಣಮಟ್ಟ: ಈ ಫೋಟೋ ಮಸುಕಾಗಿದೆ. ದಯವಿಟ್ಟು ಸ್ಪಷ್ಟವಾದ ಫೋಟೋವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
    },
    "bn": {
        "observed": "ছবিতে যা দেখা যাচ্ছে",
        "indication": "এটি কী হতে পারে",
        "care": "আপনি যা করতে পারেন",
        "precautions": "সতর্কতা",
        "doctor": "কখন ডাক্তার দেখাবেন",
        "retake": "ছবির মান: ছবিটি অস্পষ্ট বা কম আলোতে তোলা। অনুগ্রহ করে পরিষ্কার ও ভালো আলোতে তোলা ছবি আপলোড করুন।",
    },
    "mr": {
        "observed": "फोटोमध्ये काय दिसत आहे",
        "indication": "याचा संभाव्य अर्थ",
        "care": "तुम्ही काय काळजी घेऊ शकता",
        "precautions": "सावधगिरी",
        "doctor": "डॉक्टरांना केव्हा भेटावे",
        "retake": "फोटोची स्पष्टता: फोटो अस्पष्ट किंवा कमी प्रकाशात आहे. कृपया स्पष्ट फोटो अपलोड करा.",
    },
}


def _compose_readable_recommendation(res: SkinAnalysisResult, lang_code: str) -> SkinAnalysisResult:
    headers = _SKIN_HEADERS.get(lang_code, _SKIN_HEADERS["en"])
    res.language = lang_code

    sections: list[str] = []
    if not res.image_quality_ok:
        sections.append(headers["retake"])
        res.confidence = min(res.confidence, 35.0)
    if res.observed_features:
        sections.append(f"{headers['observed']}: {res.observed_features}")
    if res.possible_indication:
        sections.append(f"{headers['indication']}: {res.possible_indication}")
    if res.simple_explanation:
        sections.append(res.simple_explanation)
    if res.care_steps:
        sections.append(f"{headers['care']}:\n" + "\n".join(f"- {s}" for s in res.care_steps))
    if res.precautions:
        sections.append(f"{headers['precautions']}:\n" + "\n".join(f"- {p}" for p in res.precautions))
    if res.when_to_see_doctor:
        sections.append(f"{headers['doctor']}: {res.when_to_see_doctor}")
    sections.append(get_medical_disclaimer(lang_code))

    if sections:
        res.recommendation = "\n\n".join(sections).strip()
    return res


def analyze_skin_image_bytes(
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
    language: str = "en",
) -> SkinAnalysisResult:
    """Analyze skin image bytes using Gemini multimodal structured output in user's language."""
    lang_code = normalize_language(language)
    lang_directive = build_language_instruction(lang_code)

    prompt = f"""
    You are MediCare AI, a calm, helpful skin-screening assistant speaking to an ordinary person.

    {lang_directive}

    Analyze the uploaded skin image carefully and return a structured JSON object.

    CRITICAL RULES:
    1. First check image clarity. If the photo is blurry, too dark, far away, or does not clearly show skin, set image_quality_ok to false, explain clearly that a clearer well-lit photo is needed, and do NOT guess or invent skin symptoms.
    2. Never present the result as a confirmed medical diagnosis, and never claim certainty.
    3. Use simple, everyday words—do not return only technical dermatology terms.
    4. Clearly explain:
       - observed_features: what is visibly seen in the uploaded image
       - possible_indication: what it might indicate (cautiously)
       - simple_explanation: easy-to-understand explanation including why an image alone cannot confirm the exact cause
       - care_steps: gentle, safe everyday skin care (NEVER recommend prescription medicines or treatment plans)
       - precautions: practical precautions (e.g., avoid squeezing, scratching, or harsh products)
       - when_to_see_doctor: clear signs for consulting a dermatologist
    5. Set severity strictly to "Low", "Medium", or "High".
    6. Write ALL human-readable fields (condition, observed_features, possible_indication, simple_explanation, care_steps, precautions, when_to_see_doctor, recommendation) in the target language specified above.
    """

    optimized_bytes, optimized_mime = optimize_image_bytes_for_ai(image_bytes, mime_type)
    structured = generate_structured_output(
        prompt,
        SkinAnalysisResult,
        media_bytes=optimized_bytes,
        mime_type=optimized_mime,
        thinking_level="low",
    )
    return _compose_readable_recommendation(structured, lang_code)
