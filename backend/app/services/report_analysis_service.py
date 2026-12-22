from concurrent.futures import ThreadPoolExecutor
import re
from collections import defaultdict
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.services.gemini_service import generate_structured_output, generate_text
from app.utils.exceptions import OCRServiceError
from app.utils.language_utils import build_language_instruction, normalize_language
from app.utils.logging_config import get_logger

logger = get_logger("services.report_analysis")

_CHUNK_SIZE = 12000
_MAX_CHUNKS = 5

_UNITLESS_TESTS = {"inr", "ph", "specific gravity"}


class LabMeasurement(BaseModel):
    test_name: str = Field(description="Exact test or biomarker name from the report")
    measured_value: str = Field(description="Exact measured value from the report")
    unit: Optional[str] = Field(default=None, description="Unit of measurement ONLY if present in report")
    reference_range: Optional[str] = Field(
        default=None,
        description="Reference range ONLY if explicitly stated in the report; otherwise null",
    )
    status: Literal["Normal", "High", "Low", "Abnormal", "Indeterminate"] = Field(
        description="Indicator based strictly on provided report values and reference ranges"
    )
    category: Literal["green_normal", "red_attention", "yellow_review"] = Field(
        default="yellow_review",
        description="green_normal if within range, red_attention if High/Low/Abnormal, yellow_review if missing range/unit/uncertain/conflicting",
    )
    what_it_measures: str = Field(
        default="",
        description="Simple everyday explanation of what this test checks in the body",
    )
    explanation: str = Field(
        default="",
        description="Plain-language explanation of what this specific result means",
    )
    why_it_matters: Optional[str] = Field(
        default=None,
        description="Why this result may matter (primarily for red_attention or yellow_review)",
    )
    recommendations: list[str] = Field(
        default_factory=list,
        description="Practical, safe next steps specific to this finding (empty for normal results)",
    )
    follow_up_guidance: Optional[str] = Field(
        default=None,
        description="Whether medical follow-up is appropriate and how soon",
    )
    review_reason: Optional[str] = Field(
        default=None,
        description="Clear reason why this test is placed in yellow_review (if applicable)",
    )
    note: Optional[str] = Field(default=None, description="Brief plain-language note")


class ReportAnalysisStructured(BaseModel):
    summary: str = Field(description="Concise plain-language summary of the most important findings")
    simple_explanation: str = Field(
        description="Patient-friendly overview in simple everyday language without jargon"
    )
    measurements: list[LabMeasurement] = Field(
        default_factory=list,
        description="All extracted lab tests with values, units, ranges, and color categories",
    )
    total_tests: int = Field(default=0, description="Total number of tests analyzed")
    normal_count: int = Field(default=0, description="Number of GREEN — LOOKING NORMAL tests")
    abnormal_count: int = Field(default=0, description="Number of RED — NEEDS ATTENTION tests")
    review_count: int = Field(default=0, description="Number of YELLOW — NEEDS REVIEW tests")
    green_normal: list[LabMeasurement] = Field(default_factory=list)
    red_attention: list[LabMeasurement] = Field(default_factory=list)
    yellow_review: list[LabMeasurement] = Field(default_factory=list)
    abnormal_findings: list[str] = Field(default_factory=list)
    normal_findings: list[str] = Field(default_factory=list)
    health_risks: list[str] = Field(default_factory=list)
    important_observations: list[str] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    recommendations_next_steps: list[str] = Field(default_factory=list)
    urgent_attention_needed: bool = Field(
        default=False,
        description="True only if a finding appears potentially urgent and warrants prompt medical evaluation",
    )
    urgent_guidance: Optional[str] = Field(
        default=None,
        description="Urgency guidance if urgent_attention_needed is true",
    )
    disclaimer: str = Field(
        description="Clear disclaimer stating reference ranges are not diagnoses and advising clinician consultation"
    )
    language: str = Field(default="en")


_REPORT_UI_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "counts_heading": "Report Overview",
        "total": "Total tests analyzed",
        "normal_c": "Normal (Green)",
        "attention_c": "Needs attention (Red)",
        "review_c": "Needs review (Yellow)",
        "green_h": "Green — Looking Normal",
        "red_h": "Red — Needs Attention",
        "yellow_h": "Yellow — Needs Review",
        "summary_h": "Overall Summary",
        "recs_h": "Recommendations and Next Steps",
        "risks_h": "Important Considerations",
        "disclaimer_h": "Medical Disclaimer",
        "ref_label": "Reference range",
        "status_label": "Status",
        "measures_label": "What it measures",
        "explanation_label": "Explanation",
        "why_label": "Why it matters",
        "followup_label": "Follow-up",
        "review_why_label": "Why review is needed",
        "status_normal": "NORMAL",
        "status_high": "HIGH",
        "status_low": "LOW",
        "status_abnormal": "ABNORMAL",
        "status_review": "NEEDS REVIEW",
        "none_in_cat": "No tests in this category.",
        "missing_ref_reason": "The laboratory reference range is not shown in the uploaded report.",
        "missing_unit_reason": "The unit of measurement is missing or unclear in the uploaded report.",
        "conflict_reason": "Conflicting values were found in the report for this test.",
        "uncertain_reason": "The extracted value or status is uncertain and should be verified against the original report.",
        "ask_doctor": "Question to ask your doctor",
        "default_disclaimer": "This explanation helps you understand your lab numbers in simple words. Laboratory reference ranges are general comparison guides, not a medical diagnosis. Always share this report with a qualified doctor.",
    },
    "hi": {
        "counts_heading": "रिपोर्ट का संक्षिप्त विवरण",
        "total": "कुल जाँच किए गए टेस्ट",
        "normal_c": "सामान्य (हरा)",
        "attention_c": "ध्यान देने योग्य (लाल)",
        "review_c": "समीक्षा आवश्यक (पीला)",
        "green_h": "हरा — सामान्य दिखने वाले परिणाम",
        "red_h": "लाल — ध्यान देने योग्य परिणाम",
        "yellow_h": "पीला — समीक्षा आवश्यक",
        "summary_h": "समग्र सारांश",
        "recs_h": "सुझाव और अगले कदम",
        "risks_h": "मुख्य ध्यान देने योग्य बातें",
        "disclaimer_h": "चिकित्सीय अस्वीकरण",
        "ref_label": "सामान्य सीमा (रेफरेंस रेंज)",
        "status_label": "स्थिति",
        "measures_label": "यह टेस्ट क्या जांचता है",
        "explanation_label": "सरल व्याख्या",
        "why_label": "यह क्यों महत्वपूर्ण है",
        "followup_label": "डॉक्टर से परामर्श",
        "review_why_label": "समीक्षा क्यों आवश्यक है",
        "status_normal": "सामान्य (NORMAL)",
        "status_high": "अधिक (HIGH)",
        "status_low": "कम (LOW)",
        "status_abnormal": "असामान्य (ABNORMAL)",
        "status_review": "समीक्षा आवश्यक",
        "none_in_cat": "इस श्रेणी में कोई टेस्ट नहीं है।",
        "missing_ref_reason": "अपलोड की गई रिपोर्ट में सामान्य सीमा (रेफरेंस रेंज) नहीं दी गई है।",
        "missing_unit_reason": "रिपोर्ट में माप की इकाई (यूनिट) स्पष्ट नहीं है।",
        "conflict_reason": "रिपोर्ट में इस टेस्ट के लिए एक से अधिक अलग-अलग मान मिले हैं।",
        "uncertain_reason": "निकाला गया मान स्पष्ट नहीं है, मूल रिपोर्ट से मिलान करें।",
        "ask_doctor": "डॉक्टर से पूछने योग्य प्रश्न",
        "default_disclaimer": "यह जानकारी केवल आसान समझ के लिए है। लैब की सामान्य सीमा केवल तुलना के लिए होती है, यह कोई चिकित्सीय निदान नहीं है। कृपया हमेशा अपने डॉक्टर से सलाह लें।",
    },
    "te": {
        "counts_heading": "రిపోర్ట్ సారాంశ సంఖ్యలు",
        "total": "మొత్తం పరీక్షలు",
        "normal_c": "సాధారణం (ఆకుపచ్చ)",
        "attention_c": "శ్రద్ధ అవసరం (ఎరుపు)",
        "review_c": "సమీక్ష అవసరం (పసుపు)",
        "green_h": "ఆకుపచ్చ — సాధారణంగా ఉన్న పరీక్షలు",
        "red_h": "ఎరుపు — శ్రద్ధ అవసరమైన పరీక్షలు",
        "yellow_h": "పసుపు — సమీక్ష అవసరమైన పరీక్షలు",
        "summary_h": "మొత్తం సారాంశం",
        "recs_h": "సూచనలు మరియు తదుపరి చర్యలు",
        "risks_h": "ముఖ్య గమనికలు",
        "disclaimer_h": "వైద్య గమనిక",
        "ref_label": "సాధారణ పరిధి",
        "status_label": "స్థితి",
        "measures_label": "ఈ పరీక్ష ఏమి చూస్తుంది",
        "explanation_label": "సులభమైన వివరణ",
        "why_label": "ఇది ఎందుకు ముఖ్యం",
        "followup_label": "డాక్టర్ సలహా",
        "review_why_label": "సమీక్ష ఎందుకు అవసరం",
        "status_normal": "సాధారణం (NORMAL)",
        "status_high": "ఎక్కువ (HIGH)",
        "status_low": "తక్కువ (LOW)",
        "status_abnormal": "అసాధారణం",
        "status_review": "సమీక్ష అవసరం",
        "none_in_cat": "ఈ విభాగంలో పరీక్షలు లేవు.",
        "missing_ref_reason": "అప్‌లోడ్ చేసిన రిపోర్ట్‌లో సాధారణ పరిధి ఇవ్వబడలేదు.",
        "missing_unit_reason": "రిపోర్ట్‌లో కొలత యూనిట్ స్పష్టంగా లేదు.",
        "conflict_reason": "ఈ పరీక్షకు రిపోర్ట్‌లో వేర్వేరు విలువలు కనిపించాయి.",
        "uncertain_reason": "రిపోర్ట్‌లోని విలువ స్పష్టంగా లేదు, అసలు రిపోర్ట్‌తో సరిచూడండి.",
        "ask_doctor": "డాక్టర్‌ను అడగవలసిన ప్రశ్న",
        "default_disclaimer": "ఈ వివరణ మీ రిపోర్ట్‌ను సులభంగా అర్థం చేసుకోవడానికి మాత్రమే. ల్యాబ్ సాధారణ పరిధి అనేది పోలిక కోసం మాత్రమే, ఇది వైద్య నిర్ధారణ కాదు. దయచేసి ఎల్లప్పుడూ డాక్టర్‌ను సంప్రదించండి.",
    },
    "ta": {
        "counts_heading": "அறிக்கை சுருக்க விவரம்",
        "total": "பகுப்பாய்வு செய்யப்பட்ட மொத்த சோதனைகள்",
        "normal_c": "சாதாரணம் (பச்சை)",
        "attention_c": "கவனம் தேவை (சிவப்பு)",
        "review_c": "மறுஆய்வு தேவை (மஞ்சள்)",
        "green_h": "பச்சை — சாதாரணமாக உள்ளவை",
        "red_h": "சிவப்பு — கவனம் தேவைப்படுபவை",
        "yellow_h": "மஞ்சள் — மறுஆய்வு தேவைப்படுபவை",
        "summary_h": "ஒட்டுமொத்த சுருக்கம்",
        "recs_h": "பரிந்துரைகள் மற்றும் அடுத்த படிகள்",
        "risks_h": "முக்கிய குறிப்புகள்",
        "disclaimer_h": "மருத்துவ பொறுப்புத் துறப்பு",
        "ref_label": "வழக்கமான வரம்பு",
        "status_label": "நிலை",
        "measures_label": "இந்த சோதனை என்ன அளவிடுகிறது",
        "explanation_label": "எளிய விளக்கம்",
        "why_label": "இது ஏன் முக்கியம்",
        "followup_label": "மருத்துவ ஆலோசனை",
        "review_why_label": "மறுஆய்வு தேவைப்படும் காரணம்",
        "status_normal": "சாதாரணம் (NORMAL)",
        "status_high": "அதிகம் (HIGH)",
        "status_low": "குறைவு (LOW)",
        "status_abnormal": "மாறுபட்டது",
        "status_review": "மறுஆய்வு தேவை",
        "none_in_cat": "இந்தப் பிரிவில் சோதனைகள் இல்லை.",
        "missing_ref_reason": "அறிக்கையில் வழக்கமான வரம்பு குறிப்பிடப்படவில்லை.",
        "missing_unit_reason": "அறிக்கையில் அளவீட்டு அலகு தெளிவாக இல்லை.",
        "conflict_reason": "இந்த சோதனைக்கு முரண்பட்ட மதிப்புகள் காணப்படுகின்றன.",
        "uncertain_reason": "பிரித்தெடுக்கப்பட்ட மதிப்பு தெளிவாக இல்லை.",
        "ask_doctor": "மருத்துவரிடம் கேட்க வேண்டிய கேள்வி",
        "default_disclaimer": "இது எளிய புரிதலுக்காக மட்டுமே. ஆய்வக வரம்புகள் மருத்துவ நோயறிதல் அல்ல. எப்போதும் மருத்துவரை அணுகவும்.",
    },
    "ml": {
        "counts_heading": "റിപ്പോർട്ട് സംഗ്രഹം",
        "total": "പരിശോധിച്ച ആകെ ടെസ്റ്റുകൾ",
        "normal_c": "സാധാരണം (പച്ച)",
        "attention_c": "ശ്രദ്ധ ആവശ്യമാണ് (ചുവപ്പ്)",
        "review_c": "അവലോകനം ആവശ്യമാണ് (മഞ്ഞ)",
        "green_h": "പച്ച — സാധാരണ നിലയിലുള്ളവ",
        "red_h": "ചുവപ്പ് — ശ്രദ്ധ ആവശ്യമുള്ളവ",
        "yellow_h": "മഞ്ഞ — അവലോകനം ആവശ്യമുള്ളവ",
        "summary_h": "മൊത്തത്തിലുള്ള സംഗ്രഹം",
        "recs_h": "നിർദ്ദേശങ്ങളും അടുത്ത ഘട്ടങ്ങളും",
        "risks_h": "പ്രധാന കാര്യങ്ങൾ",
        "disclaimer_h": "മെഡിക്കൽ അറിയിപ്പ്",
        "ref_label": "സാധാരണ പരിധി",
        "status_label": "നില",
        "measures_label": "ഈ ടെസ്റ്റ് എന്താണ് പരിശോധിക്കുന്നത്",
        "explanation_label": "ലളിതമായ വിശദീകരണം",
        "why_label": "എന്തുകൊണ്ട് ഇത് പ്രധാനമാണ്",
        "followup_label": "ഡോക്ടറെ കാണേണ്ടത്",
        "review_why_label": "അവലോകനം ആവശ്യമായ കാരണം",
        "status_normal": "സാധാരണം (NORMAL)",
        "status_high": "കൂടുതൽ (HIGH)",
        "status_low": "കുറവ് (LOW)",
        "status_abnormal": "അസാധാരണം",
        "status_review": "അവലോകനം ആവശ്യമാണ്",
        "none_in_cat": "ഈ വിഭാഗത്തിൽ ടെസ്റ്റുകൾ ഇല്ല.",
        "missing_ref_reason": "റിപ്പോർട്ടിൽ സാധാരണ പരിധി നൽകിയിട്ടില്ല.",
        "missing_unit_reason": "റിപ്പോർട്ടിൽ അളവ് യൂണിറ്റ് വ്യക്തമല്ല.",
        "conflict_reason": "ഈ ടെസ്റ്റിന് വ്യത്യസ്ത മൂല്യങ്ങൾ കണ്ടെത്തി.",
        "uncertain_reason": "ലഭിച്ച മൂല്യം വ്യക്തമല്ല.",
        "ask_doctor": "ഡോക്ടറോട് ചോദിക്കാവുന്ന ചോദ്യം",
        "default_disclaimer": "ഇത് ലളിതമായ അറിവിനായി മാത്രമാണ്, രോഗനിർണയമല്ല. ദയവായി ഒരു ഡോക്ടറെ കാണുക.",
    },
    "kn": {
        "counts_heading": "ವರದಿಯ ಸಾರಾಂಶ",
        "total": "ಪರಿಶೀಲಿಸಿದ ಒಟ್ಟು ಪರೀಕ್ಷೆಗಳು",
        "normal_c": "ಸಾಮಾನ್ಯ (ಹಸಿರು)",
        "attention_c": "ಗಮನ ಅಗತ್ಯ (ಕೆಂಪು)",
        "review_c": "ಪರಿಶೀಲನೆ ಅಗತ್ಯ (ಹಳದಿ)",
        "green_h": "ಹಸಿರು — ಸಾಮಾನ್ಯವಾಗಿರುವ ಪರೀಕ್ಷೆಗಳು",
        "red_h": "ಕೆಂಪು — ಗಮನ ಅಗತ್ಯವಿರುವ ಪರೀಕ್ಷೆಗಳು",
        "yellow_h": "ಹಳದಿ — ಪರಿಶೀಲನೆ ಅಗತ್ಯವಿರುವ ಪರೀಕ್ಷೆಗಳು",
        "summary_h": "ಒಟ್ಟಾರೆ ಸಾರಾಂಶ",
        "recs_h": "ಸಲಹೆಗಳು ಮತ್ತು ಮುಂದಿನ ಹಂತಗಳು",
        "risks_h": "ಪ್ರಮುಖ ಅಂಶಗಳು",
        "disclaimer_h": "ವೈದ್ಯಕೀಯ ಸೂಚನೆ",
        "ref_label": "ಸಾಮಾನ್ಯ ಮಿತಿ",
        "status_label": "ಸ್ಥಿತಿ",
        "measures_label": "ಈ ಪರೀಕ್ಷೆ ಏನನ್ನು ಅಳೆಯುತ್ತದೆ",
        "explanation_label": "ಸರಳ ವಿವರಣೆ",
        "why_label": "ಇದು ಏಕೆ ಮುಖ್ಯ",
        "followup_label": "ವೈದ್ಯರ ಸಲಹೆ",
        "review_why_label": "ಪರಿಶೀಲನೆ ಏಕೆ ಅಗತ್ಯ",
        "status_normal": "ಸಾಮಾನ್ಯ (NORMAL)",
        "status_high": "ಹೆಚ್ಚು (HIGH)",
        "status_low": "ಕಡಿಮೆ (LOW)",
        "status_abnormal": "ಅಸಾಮಾನ್ಯ",
        "status_review": "ಪರಿಶೀಲನೆ ಅಗತ್ಯ",
        "none_in_cat": "ಈ ವಿಭಾಗದಲ್ಲಿ ಯಾವುದೇ ಪರೀಕ್ಷೆಗಳಿಲ್ಲ.",
        "missing_ref_reason": "ವರದಿಯಲ್ಲಿ ಸಾಮಾನ್ಯ ಮಿತಿ ನೀಡಲಾಗಿಲ್ಲ.",
        "missing_unit_reason": "ವರದಿಯಲ್ಲಿ ಅಳತೆಯ ಘಟಕ ಸ್ಪಷ್ಟವಾಗಿಲ್ಲ.",
        "conflict_reason": "ಈ ಪರೀಕ್ಷೆಗೆ ಪರಸ್ಪರ ಭಿನ್ನ ಮೌಲ್ಯಗಳು ಕಂಡುಬಂದಿವೆ.",
        "uncertain_reason": "ಪಡೆದ ಮೌಲ್ಯವು ಸ್ಪಷ್ಟವಾಗಿಲ್ಲ.",
        "ask_doctor": "ವೈದ್ಯರನ್ನು ಕೇಳಬಹುದಾದ ಪ್ರಶ್ನೆ",
        "default_disclaimer": "ಇದು ಕೇವಲ ಸಾಮಾನ್ಯ ತಿಳುವಳಿಕೆಗಾಗಿ ಮಾತ್ರ, ವೈದ್ಯಕೀಯ ರೋಗನಿರ್ಣಯವಲ್ಲ. ದಯವಿಟ್ಟು ವೈದ್ಯರನ್ನು ಸಂಪರ್ಕಿಸಿ.",
    },
    "bn": {
        "counts_heading": "রিপোর্টের সারসংক্ষেপ",
        "total": "মোট পরীক্ষিত টেস্ট",
        "normal_c": "স্বাভাবিক (সবুজ)",
        "attention_c": "মনোযোগ প্রয়োজন (লাল)",
        "review_c": "পর্যালোচনা প্রয়োজন (হলুদ)",
        "green_h": "সবুজ — স্বাভাবিক ফলাফল",
        "red_h": "লাল — মনোযোগ প্রয়োজন",
        "yellow_h": "হলুদ — পর্যালোচনা প্রয়োজন",
        "summary_h": "সামগ্রিক সারসংক্ষেপ",
        "recs_h": "পরামর্শ ও পরবর্তী পদক্ষেপ",
        "risks_h": "গুরুত্বপূর্ণ বিষয়",
        "disclaimer_h": "চিকিৎসা সংক্রান্ত সতর্কতা",
        "ref_label": "স্বাভাবিক সীমা",
        "status_label": "অবস্থা",
        "measures_label": "এই পরীক্ষা কী পরিমাপ করে",
        "explanation_label": "সহজ ব্যাখ্যা",
        "why_label": "কেন এটি গুরুত্বপূর্ণ",
        "followup_label": "ডাক্তারের পরামর্শ",
        "review_why_label": "কেন পর্যালোচনা প্রয়োজন",
        "status_normal": "স্বাভাবিক (NORMAL)",
        "status_high": "বেশি (HIGH)",
        "status_low": "কম (LOW)",
        "status_abnormal": "অস্বাভাবিক",
        "status_review": "পর্যালোচনা প্রয়োজন",
        "none_in_cat": "এই বিভাগে কোনো পরীক্ষা নেই।",
        "missing_ref_reason": "রিপোর্টে স্বাভাবিক সীমা উল্লেখ করা হয়নি।",
        "missing_unit_reason": "রিপোর্টে পরিমাপের একক স্পষ্ট নয়।",
        "conflict_reason": "এই পরীক্ষার জন্য রিপোর্টে ভিন্ন ভিন্ন মান পাওয়া গেছে।",
        "uncertain_reason": "প্রাপ্ত মানটি অনিশ্চিত।",
        "ask_doctor": "ডাক্তারকে জিজ্ঞাসা করার প্রশ্ন",
        "default_disclaimer": "এই ব্যাখ্যা শুধুমাত্র সহজ বোঝার জন্য, এটি কোনো চিকিৎসা নির্ণয় নয়। অনুগ্রহ করে ডাক্তারের পরামর্শ নিন।",
    },
    "mr": {
        "counts_heading": "अहवालाचा गोषवारा",
        "total": "एकूण तपासलेल्या चाचण्या",
        "normal_c": "सामान्य (हिरवा)",
        "attention_c": "लक्ष देणे आवश्यक (लाल)",
        "review_c": "पुनरावलोकन आवश्यक (पिवळा)",
        "green_h": "हिरवा — सामान्य दिसणारे परिणाम",
        "red_h": "लाल — लक्ष देणे आवश्यक",
        "yellow_h": "पिवळा — पुनरावलोकन आवश्यक",
        "summary_h": "एकूण सारांश",
        "recs_h": "सूचना आणि पुढील पावले",
        "risks_h": "महत्त्वाच्या बाबी",
        "disclaimer_h": "वैद्यकीय सूचना",
        "ref_label": "सामान्य मर्यादा",
        "status_label": "स्थिती",
        "measures_label": "ही चाचणी काय तपासते",
        "explanation_label": "सोपे स्पष्टीकरण",
        "why_label": "हे का महत्त्वाचे आहे",
        "followup_label": "डॉक्टरांचा सल्ला",
        "review_why_label": "पुनरावलोकनाचे कारण",
        "status_normal": "सामान्य (NORMAL)",
        "status_high": "जास्त (HIGH)",
        "status_low": "कमी (LOW)",
        "status_abnormal": "असामान्य",
        "status_review": "पुनरावलोकन आवश्यक",
        "none_in_cat": "या वर्गात कोणतीही चाचणी नाही.",
        "missing_ref_reason": "अहवालात सामान्य मर्यादा दिलेली नाही.",
        "missing_unit_reason": "अहवालात मोजमापाचे एकक स्पष्ट नाही.",
        "conflict_reason": "या चाचणीसाठी अहवालात वेगवेगळी मूल्ये आढळली आहेत.",
        "uncertain_reason": "काढलेले मूल्य अस्पष्ट आहे.",
        "ask_doctor": "डॉक्टरांना विचारण्याचा प्रश्न",
        "default_disclaimer": "ही माहिती केवळ सोप्या समजुतीसाठी आहे, हे वैद्यकीय निदान नाही. कृपया डॉक्टरांचा सल्ला घ्या.",
    },
}


def _chunk_text(text: str, chunk_size: int = _CHUNK_SIZE) -> list[str]:
    if len(text) <= chunk_size:
        return [text]
    chunks: list[str] = []
    start = 0
    while start < len(text) and len(chunks) < _MAX_CHUNKS:
        end = min(len(text), start + chunk_size)
        if end < len(text):
            newline_pos = text.rfind("\n", start, end)
            if newline_pos > start + chunk_size // 2:
                end = newline_pos
        chunks.append(text[start:end].strip())
        start = end
    return [c for c in chunks if c]


def _summarize_chunk(chunk: str, idx: int, total: int) -> str:
    prompt = f"""
    You are MediCare AI. Extract all lab test names, exact numeric values, units,
    reference ranges (ONLY if explicitly present), dates, and clinician notes
    from part {idx} of {total} of this medical report.

    Rules:
    - Preserve exact source values, dates, and units.
    - Preserve conflicting values if a test appears more than once.
    - NEVER invent measurements, units, or reference ranges not written in the text.

    Report Part {idx}:
    {chunk}
    """
    return generate_text(prompt, thinking_level="low", task_type="chunk_extract")


_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_MULTI_DOT_NUM_RE = re.compile(r"\d+\.\d+\.\d+")
_MULTI_WS_RE = re.compile(r"\s+")
_UNCERTAIN_MARKERS = ("unclear", "illegible", "pending", "approx", "unknown", "n/a", "corrupt")


def _normalize_test_key(name: str) -> str:
    return _NON_ALNUM_RE.sub("", (name or "").lower())


def _is_missing_str(val: Optional[str]) -> bool:
    if not val:
        return True
    cleaned = val.strip().lower()
    return cleaned in {"", "n/a", "na", "none", "null", "unknown", "-", "--", "not provided", "missing"}


def _is_uncertain_value(val: str) -> bool:
    cleaned = (val or "").strip().lower()
    if not cleaned or "?" in cleaned or "#" in cleaned or "*" in cleaned:
        return True
    if _MULTI_DOT_NUM_RE.search(cleaned):
        return True
    return any(marker in cleaned for marker in _UNCERTAIN_MARKERS)


_SINGLE_NUM_RE = re.compile(r"^\s*([+-]?\d[\d,]*(?:\.\d+)?)\s*$")
_RANGE_RE = re.compile(
    r"^\s*([+-]?\d[\d,]*(?:\.\d+)?)\s*(?:-|–|—|\bto\b)\s*([+-]?\d[\d,]*(?:\.\d+)?)"
    r"(?:\s*[A-Za-z%/µμ0-9^·\-\s]*)?$",
    re.IGNORECASE,
)
_UPPER_RE = re.compile(
    r"^\s*(<=|<|less\s+than|up\s+to)\s*([+-]?\d[\d,]*(?:\.\d+)?)"
    r"(?:\s*[A-Za-z%/µμ0-9^·\-\s]*)?$",
    re.IGNORECASE,
)
_LOWER_RE = re.compile(
    r"^\s*(>=|>|greater\s+than|above)\s*([+-]?\d[\d,]*(?:\.\d+)?)"
    r"(?:\s*[A-Za-z%/µμ0-9^·\-\s]*)?$",
    re.IGNORECASE,
)


def _parse_numeric_value(val: str) -> Optional[float]:
    m = _SINGLE_NUM_RE.match(val or "")
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ""))
    except ValueError:
        return None


def _classify_against_single_range(value: float, ref_str: str) -> Optional[Literal["Normal", "High", "Low"]]:
    """Deterministically verify value against an unambiguous single numeric reference range."""
    cleaned = (ref_str or "").strip()
    if not cleaned:
        return None
    # Skip multi-tier / sex-specific / age-specific range strings
    lowered = cleaned.lower()
    if any(k in lowered for k in ("male", "female", "men", "women", "adult", "child", "borderline", "trimester", ";", ",")):
        return None

    m_range = _RANGE_RE.match(cleaned)
    if m_range:
        try:
            low = float(m_range.group(1).replace(",", ""))
            high = float(m_range.group(2).replace(",", ""))
            if low <= high:
                if value < low:
                    return "Low"
                if value > high:
                    return "High"
                return "Normal"
        except ValueError:
            return None

    m_upper = _UPPER_RE.match(cleaned)
    if m_upper:
        try:
            op = m_upper.group(1).lower()
            limit = float(m_upper.group(2).replace(",", ""))
            if "<=" in op or "up" in op:
                return "Normal" if value <= limit else "High"
            return "Normal" if value < limit else "High"
        except ValueError:
            return None

    m_lower = _LOWER_RE.match(cleaned)
    if m_lower:
        try:
            op = m_lower.group(1).lower()
            limit = float(m_lower.group(2).replace(",", ""))
            if ">=" in op:
                return "Normal" if value >= limit else "Low"
            return "Normal" if value > limit else "Low"
        except ValueError:
            return None

    return None


def _enforce_color_categorization(
    structured: ReportAnalysisStructured,
    lang_code: str,
) -> ReportAnalysisStructured:
    """Deterministically enforce Green / Red / Yellow categories and counts."""
    labels = _REPORT_UI_STRINGS.get(lang_code, _REPORT_UI_STRINGS["en"])
    structured.language = lang_code

    by_key: dict[str, set[str]] = defaultdict(set)
    keys: list[str] = []
    for m in structured.measurements:
        key = _normalize_test_key(m.test_name)
        keys.append(key)
        by_key[key].add(_MULTI_WS_RE.sub(" ", (m.measured_value or "").strip().lower()))
    conflicting_keys = {k for k, vals in by_key.items() if len(vals) > 1}

    green_list: list[LabMeasurement] = []
    red_list: list[LabMeasurement] = []
    yellow_list: list[LabMeasurement] = []

    for m, key in zip(structured.measurements, keys):
        is_unitless = (m.test_name or "").strip().lower() in _UNITLESS_TESTS
        missing_ref = _is_missing_str(m.reference_range)
        missing_unit = (not is_unitless) and _is_missing_str(m.unit)
        uncertain_val = _is_uncertain_value(m.measured_value)
        is_conflict = key in conflicting_keys

        if missing_ref:
            m.reference_range = None
        if missing_unit:
            m.unit = None

        reasons: list[str] = []
        if is_conflict:
            reasons.append(labels["conflict_reason"])
        if missing_ref:
            reasons.append(labels["missing_ref_reason"])
        if missing_unit:
            reasons.append(labels["missing_unit_reason"])
        if uncertain_val or (m.status == "Indeterminate" and not reasons):
            reasons.append(m.review_reason or labels["uncertain_reason"])

        if reasons:
            m.category = "yellow_review"
            m.status = "Indeterminate"
            m.review_reason = reasons[0] if len(reasons) == 1 else " ".join(dict.fromkeys(reasons))
            if not m.explanation:
                m.explanation = m.note or m.review_reason
            yellow_list.append(m)
        else:
            # Deterministic numeric check against single unambiguous laboratory reference range
            num_val = _parse_numeric_value(m.measured_value)
            checked_status = (
                _classify_against_single_range(num_val, m.reference_range or "")
                if num_val is not None and m.reference_range
                else None
            )
            if checked_status in {"High", "Low"}:
                m.status = checked_status
            elif checked_status == "Normal" and m.status in {"High", "Low", "Normal"}:
                m.status = "Normal"

            if m.status in {"High", "Low", "Abnormal"}:
                m.category = "red_attention"
                m.review_reason = None
                if not m.explanation and m.note:
                    m.explanation = m.note
                red_list.append(m)
            else:
                m.category = "green_normal"
                m.status = "Normal"
                m.review_reason = None
                m.recommendations = []
                if not m.explanation and m.note:
                    m.explanation = m.note
                green_list.append(m)

    structured.green_normal = green_list
    structured.red_attention = red_list
    structured.yellow_review = yellow_list
    structured.total_tests = len(structured.measurements)
    structured.normal_count = len(green_list)
    structured.abnormal_count = len(red_list)
    structured.review_count = len(yellow_list)

    structured.normal_findings = [
        f"{m.test_name}: {m.measured_value}{f' {m.unit}' if m.unit else ''} ({labels['status_normal']})"
        for m in green_list
    ]
    structured.abnormal_findings = [
        f"{m.test_name}: {m.measured_value}{f' {m.unit}' if m.unit else ''} ({m.status})"
        for m in red_list
    ]
    if not structured.disclaimer or not structured.disclaimer.strip():
        structured.disclaimer = labels["default_disclaimer"]
    return structured


def analyze_medical_report_structured(
    report_text: str,
    language: str = "en",
) -> ReportAnalysisStructured:
    """Analyze extracted report text and return a Pydantic-validated, color-categorized analysis."""
    cleaned = (report_text or "").strip()
    if len(cleaned) < 15 or not any(ch.isalnum() for ch in cleaned):
        raise OCRServiceError(
            "The uploaded document does not contain enough readable text for analysis."
        )

    lang_code = normalize_language(language)
    lang_directive = build_language_instruction(lang_code)

    chunks = _chunk_text(cleaned)
    if len(chunks) > 1:
        logger.info("Chunking long medical report into %d sections concurrently", len(chunks))
        with ThreadPoolExecutor(max_workers=min(3, len(chunks))) as pool:
            condensed_parts = list(
                pool.map(
                    lambda pair: _summarize_chunk(pair[1], pair[0] + 1, len(chunks)),
                    enumerate(chunks),
                )
            )
        analysis_input = "\n\n---\n\n".join(condensed_parts)
    else:
        analysis_input = chunks[0]

    prompt = f"""
    You are MediCare AI — a kind, patient, trustworthy doctor-style communicator explaining a lab report
    to an ordinary person with NO medical background.

    {lang_directive}

    Analyze the extracted medical report text below and return a valid structured JSON object.

    CRITICAL ACCURACY & SAFETY RULES:
    1. Preserve exact test names, numeric values, units, and reference ranges from the report.
    2. NEVER invent missing measurements, units, or reference ranges. If a reference range is missing, set reference_range to null and status to "Indeterminate". If a unit is missing, set unit to null.
    3. If conflicting values appear for the same test, keep EVERY reported measurement separately and place them in yellow_review.
    4. Categorize each test accurately:
       - "green_normal": Value is clearly within the report's provided reference range and unit is present. Provide what_it_measures and a short, reassuring plain-language explanation. Leave recommendations empty ([]) for normal tests.
       - "red_attention": Value is High, Low, or Abnormal relative to the report's reference range. Clearly set status to "High" or "Low" (or "Abnormal"), explain what_it_measures, what the result means in everyday words, why_it_matters, practical specific recommendations, and follow_up_guidance.
       - "yellow_review": Reference range is missing, unit is missing/unclear, value is uncertain, or conflicting values exist. Set status to "Indeterminate" and explain review_reason clearly.
    5. For EVERY test, make sure the explanation clearly covers in simple everyday words: (a) what the test measures, (b) what the reported value means, (c) whether it is within the provided reference range, and (d) for abnormal/uncertain results, why it matters and tailored practical next steps.
    6. NEVER diagnose a disease from an isolated test result (for example, do not diagnose "anemia" from low hemoglobin alone or "diabetes" from one high glucose/HbA1c alone), and NEVER recommend specific medications or supplements without clinical basis. Explain that reference ranges are typical lab comparison guides—not a diagnosis—and a doctor evaluates them with symptoms and history.
    7. Avoid frightening or definitive wording, and do not give generic filler advice unrelated to the actual findings.
    8. Flag urgent_attention_needed = true ONLY if a value looks markedly abnormal/urgent and give calm urgent_guidance.
    9. Write ALL human-readable fields (summary, simple_explanation, what_it_measures, explanation, why_it_matters, recommendations, follow_up_guidance, review_reason, recommendations_next_steps, follow_up_questions, disclaimer) in the target language specified above.

    Extracted Report Text:
    {analysis_input}
    """

    structured = generate_structured_output(
        prompt,
        ReportAnalysisStructured,
        thinking_level="low",
    )
    return _enforce_color_categorization(structured, lang_code)


def _format_measurement_block(m: LabMeasurement, labels: dict[str, str]) -> list[str]:
    unit_part = f" {m.unit}" if m.unit else ""
    range_part = f" | {labels['ref_label']}: {m.reference_range}" if m.reference_range else ""
    if m.category == "green_normal":
        status_txt = labels["status_normal"]
    elif m.category == "yellow_review":
        status_txt = labels["status_review"]
    elif m.status == "High":
        status_txt = labels["status_high"]
    elif m.status == "Low":
        status_txt = labels["status_low"]
    else:
        status_txt = labels["status_abnormal"]

    lines = [f"- **{m.test_name}**: {m.measured_value}{unit_part}{range_part} — **{status_txt}**"]
    if m.what_it_measures:
        lines.append(f"  {labels['measures_label']}: {m.what_it_measures}")
    if m.explanation:
        lines.append(f"  {labels['explanation_label']}: {m.explanation}")
    if m.category == "yellow_review" and m.review_reason:
        lines.append(f"  {labels['review_why_label']}: {m.review_reason}")
    if m.why_it_matters and m.category != "green_normal":
        lines.append(f"  {labels['why_label']}: {m.why_it_matters}")
    if m.recommendations and m.category != "green_normal":
        for rec in m.recommendations:
            lines.append(f"  • {rec}")
    if m.follow_up_guidance and m.category != "green_normal":
        lines.append(f"  {labels['followup_label']}: {m.follow_up_guidance}")
    return lines


def format_report_markdown(structured: ReportAnalysisStructured) -> str:
    """Render Green/Red/Yellow structured analysis into clean localized markdown for the web UI."""
    lang_code = normalize_language(structured.language)
    labels = _REPORT_UI_STRINGS.get(lang_code, _REPORT_UI_STRINGS["en"])

    sections: list[str] = []

    counts_block = (
        f"## {labels['counts_heading']}\n"
        f"- **{labels['total']}**: {structured.total_tests}\n"
        f"- **{labels['normal_c']}**: {structured.normal_count}\n"
        f"- **{labels['attention_c']}**: {structured.abnormal_count}\n"
        f"- **{labels['review_c']}**: {structured.review_count}"
    )
    sections.append(counts_block)

    # 1. Green — Looking Normal
    if structured.green_normal:
        green_lines = [line for m in structured.green_normal for line in _format_measurement_block(m, labels)]
        sections.append(f"## 1. {labels['green_h']}\n" + "\n".join(green_lines))
    else:
        sections.append(f"## 1. {labels['green_h']}\n{labels['none_in_cat']}")

    # 2. Red — Needs Attention
    if structured.red_attention:
        red_lines = [line for m in structured.red_attention for line in _format_measurement_block(m, labels)]
        sections.append(f"## 2. {labels['red_h']}\n" + "\n".join(red_lines))
    else:
        sections.append(f"## 2. {labels['red_h']}\n{labels['none_in_cat']}")

    # 3. Yellow — Needs Review
    if structured.yellow_review:
        yellow_lines = [line for m in structured.yellow_review for line in _format_measurement_block(m, labels)]
        sections.append(f"## 3. {labels['yellow_h']}\n" + "\n".join(yellow_lines))
    else:
        sections.append(f"## 3. {labels['yellow_h']}\n{labels['none_in_cat']}")

    # 4. Overall Summary
    summary_parts = [p for p in [structured.summary, structured.simple_explanation] if p and p.strip()]
    if structured.urgent_attention_needed and structured.urgent_guidance:
        summary_parts.append(structured.urgent_guidance)
    sections.append(f"## 4. {labels['summary_h']}\n" + "\n\n".join(summary_parts))

    # 5. Recommendations and Next Steps
    rec_items: list[str] = list(structured.recommendations_next_steps or structured.important_observations)
    if structured.follow_up_questions:
        rec_items.extend(f"{labels['ask_doctor']}: {q}" for q in structured.follow_up_questions)
    if rec_items:
        sections.append(
            f"## 5. {labels['recs_h']}\n" + "\n".join(f"- {item}" for item in rec_items)
        )

    sections.append(f"## {labels['disclaimer_h']}\n{structured.disclaimer}")
    return "\n\n".join(sections)


def analyze_medical_report(report_text: str, language: str = "en") -> str:
    """Return formatted color-coded markdown from structured report analysis."""
    structured = analyze_medical_report_structured(report_text, language=language)
    return format_report_markdown(structured)
