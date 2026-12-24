import hashlib
import re
from typing import Callable, Literal, Optional

from pydantic import BaseModel, Field

from app.database.db import users_collection
from app.utils.metrics import track_duration
from app.utils.shared_cache import SharedTTLCache

_USER_LANG_CACHE: SharedTTLCache[Optional[str]] = SharedTTLCache(
    "user_lang",
    maxsize=2048,
    l1_ttl_seconds=15.0,
    l2_ttl_seconds=120,
)


def _user_lang_cache_key(user_email: str) -> str:
    """Stable cross-instance hashed cache key (no memory address or raw email in Redis)."""
    normalized = user_email.strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:32]


def invalidate_user_language_cache(user_email: Optional[str]) -> None:
    if not user_email:
        return
    _USER_LANG_CACHE.delete(_user_lang_cache_key(user_email))

SUPPORTED_LANGUAGES: dict[str, tuple[str, str]] = {
    "en": ("English", "English"),
    "hi": ("Hindi", "हिन्दी"),
    "te": ("Telugu", "తెలుగు"),
    "ta": ("Tamil", "தமிழ்"),
    "ml": ("Malayalam", "മലയാളം"),
    "kn": ("Kannada", "ಕನ್ನಡ"),
    "bn": ("Bengali", "বাংলা"),
    "mr": ("Marathi", "मराठी"),
}

_LANGUAGE_ALIASES: dict[str, str] = {
    "en": "en",
    "english": "en",
    "hi": "hi",
    "hindi": "hi",
    "te": "te",
    "telugu": "te",
    "ta": "ta",
    "tamil": "ta",
    "ml": "ml",
    "malayalam": "ml",
    "kn": "kn",
    "kannada": "kn",
    "bn": "bn",
    "bengali": "bn",
    "bangla": "bn",
    "mr": "mr",
    "marathi": "mr",
}

_SCRIPT_RANGES: list[tuple[str, int, int]] = [
    ("te", 0x0C00, 0x0C7F),
    ("ta", 0x0B80, 0x0BFF),
    ("ml", 0x0D00, 0x0D7F),
    ("kn", 0x0C80, 0x0CFF),
    ("bn", 0x0980, 0x09FF),
]

_MARATHI_DEVANAGARI_MARKERS = {
    "आहे", "आहेत", "नाही", "काय", "कसे", "कसा", "कशी", "माझ्या", "माझा", "माझी",
    "मला", "तुम्ही", "येथे", "सांगा", "तपासणी", "अहवाल", "औषध", "डॉक्टरांना",
}

_ROMANIZED_MARKERS: dict[str, set[str]] = {
    "te": {
        "entha", "endi", "enti", "emiti", "ela", "undi", "undha", "unda", "unna",
        "takkuva", "takkuvaga", "ekkuva", "ekkuvaga", "naaku", "naa", "nenu",
        "cheppandi", "cheppu", "enduku", "kavali", "ledu", "ayindi", "lo",
        "noppi", "jwaram", "raktham", "arogyam", "chestharu", "chestaru", "vaadataru",
    },
    "hi": {
        "mujhe", "samjhao", "samjha", "samjhaiye", "batao", "bataiye", "kya",
        "hai", "hain", "kaise", "kitna", "kitni", "mera", "meri", "mere", "nahi",
        "kyu", "kyon", "dard", "bukhar", "dawai", "dava", "khoon", "ilaj", "ka", "ki", "ke", "mein",
    },
    "ta": {
        "enna", "irukku", "iruku", "eppadi", "epdi", "sollunga", "sollu", "enakku",
        "illa", "illai", "athigam", "kammi", "yen", "vali", "marundhu", "kaichal", "la",
    },
    "ml": {
        "enthanu", "enthaanu", "undu", "undo", "engane", "parayoo", "parayu",
        "enikku", "illa", "kooduthal", "kuravu", "vedana", "pani", "marunnu",
    },
    "kn": {
        "enu", "ide", "idhe", "hege", "heli", "nanage", "nanna", "illa",
        "jasthi", "jasti", "kammi", "novu", "jvara", "maddu", "yake",
    },
    "bn": {
        "koto", "ache", "achhe", "keno", "bolun", "bolo", "amar", "kivabe",
        "kibhabe", "beshi", "kom", "byatha", "jor", "oshudh", "rakto",
    },
    "mr": {
        "kaay", "kay", "aahe", "ahe", "kasa", "kase", "sanga", "mala",
        "nahi", "jasta", "kami", "majhya", "mazya", "dukhate", "taap", "aushadh",
    },
}

_ENGLISH_STOPWORDS = {
    "what", "does", "mean", "why", "how", "is", "are", "the", "this", "that",
    "with", "for", "from", "have", "has", "can", "could", "should", "would",
    "about", "please", "explain", "tell", "high", "low", "normal",
    "my", "your", "use", "meaning",
}

_ENGLISH_MEDICAL_WORDS = {
    "fever", "symptom", "symptoms", "symtoms", "fewer", "pain", "headache",
    "cough", "cold", "blood", "sugar", "cholesterol", "hemoglobin", "vitamin",
    "thyroid", "report", "reports", "skin", "rash", "acne", "doctor",
    "appointment", "medicine", "tablet", "mild", "severe", "feeling", "tired",
    "weakness", "dizziness", "nausea", "vomiting", "stomach", "chest",
    "breathing", "allergy", "infection", "level", "range", "test", "results",
    "value", "values", "today", "days", "week", "help", "check", "need",
}

_AMBIGUOUS_SHORT_TOKENS = {
    "ok", "okay", "yes", "no", "hi", "hey", "hello", "thanks", "thank",
    "hmm", "hm", "k", "fine", "good", "done", "sure", "wow", "oh",
}

_LATIN_WORDS_RE = re.compile(r"[a-z]+")

_ROMANIZED_WORD_TO_LANGS: dict[str, tuple[str, ...]] = {}
for _code, _markers in _ROMANIZED_MARKERS.items():
    for _word in _markers:
        _prev = _ROMANIZED_WORD_TO_LANGS.get(_word)
        _ROMANIZED_WORD_TO_LANGS[_word] = (_code,) if _prev is None else (*_prev, _code)

_EXPLICIT_SWITCH_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:in|into|to)\s+english\b|\benglish\s+(?:lo|mein|me|la)\b", re.I), "en"),
    (re.compile(r"\b(?:in|into|to)\s+hindi\b|\bhindi\s+(?:lo|mein|me|la)\b|हिंदी\s*में|हिन्दी\s*में", re.I), "hi"),
    (re.compile(r"\b(?:in|into|to)\s+telugu\b|\btelugu\s+(?:lo|mein|me)\b|తెలుగులో", re.I), "te"),
    (re.compile(r"\b(?:in|into|to)\s+tamil\b|\btamil\s+(?:lo|la|mein)\b|தமிழில்", re.I), "ta"),
    (re.compile(r"\b(?:in|into|to)\s+malayalam\b|മലയാളത്തിൽ", re.I), "ml"),
    (re.compile(r"\b(?:in|into|to)\s+kannada\b|\bkannada\s+(?:lo|dalli)\b|ಕನ್ನಡದಲ್ಲಿ", re.I), "kn"),
    (re.compile(r"\b(?:in|into|to)\s+(?:bengali|bangla)\b|বাংলায়", re.I), "bn"),
    (re.compile(r"\b(?:in|into|to)\s+marathi\b|\bmarathi\s+(?:madhe|mein)\b|मराठीत", re.I), "mr"),
]


class LanguageDetectionResult(BaseModel):
    """Structured result for text and future voice language detection."""

    detected_language: str = Field(default="unknown")
    input_style: Literal["native_script", "romanized", "mixed", "english", "ambiguous"] = "ambiguous"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    explicit_requested_language: Optional[str] = None
    source: Literal["text", "voice"] = "text"


def normalize_language(lang: Optional[str]) -> str:
    """Normalize a language code or name into one of the 8 supported ISO codes (default 'en')."""
    if not lang:
        return "en"
    raw = lang.strip().lower()
    if raw in _LANGUAGE_ALIASES:
        return _LANGUAGE_ALIASES[raw]
    key = raw.split("-")[0].split("_")[0]
    return _LANGUAGE_ALIASES.get(key, "en")


def get_language_display(lang_code: str) -> tuple[str, str]:
    """Return (english_name, native_name) for a normalized language code."""
    code = normalize_language(lang_code)
    return SUPPORTED_LANGUAGES.get(code, ("English", "English"))


def detect_explicit_language_request(text: str) -> Optional[str]:
    """Detect if the user explicitly asked for a reply in a specific language."""
    if not text:
        return None
    for pattern, code in _EXPLICIT_SWITCH_PATTERNS:
        if pattern.search(text):
            return code
    return None


def _detect_indic_script(text: str) -> Optional[str]:
    if text.isascii():
        return None
    counts: dict[str, int] = {}
    devanagari_count = 0
    for ch in text:
        cp = ord(ch)
        if cp < 0x0900 or cp > 0x0D7F:
            continue
        if cp <= 0x097F:
            devanagari_count += 1
            continue
        for code, start, end in _SCRIPT_RANGES:
            if start <= cp <= end:
                counts[code] = counts.get(code, 0) + 1
                break

    if counts:
        return max(counts.items(), key=lambda item: item[1])[0]
    if devanagari_count > 0:
        if "\u0933" in text or any(marker in text for marker in _MARATHI_DEVANAGARI_MARKERS):
            return "mr"
        return "hi"
    return None


def detect_message_language(
    text: str,
    *,
    source: Literal["text", "voice"] = "text",
    llm_detector: Optional[Callable[[str], Optional[str]]] = None,
) -> LanguageDetectionResult:
    """
    Detect language from native script, romanized Indian languages, or mixed English+Indic text.
    Never confidently guesses from ambiguous one-word inputs.
    """
    cleaned = (text or "").strip()
    explicit_req = detect_explicit_language_request(cleaned)
    if not cleaned:
        return LanguageDetectionResult(
            detected_language="unknown",
            input_style="ambiguous",
            confidence=0.0,
            explicit_requested_language=explicit_req,
            source=source,
        )

    indic_lang = _detect_indic_script(cleaned)
    latin_words = _LATIN_WORDS_RE.findall(cleaned.lower())

    if indic_lang:
        style: Literal["native_script", "mixed"] = "mixed" if len(latin_words) >= 1 else "native_script"
        return LanguageDetectionResult(
            detected_language=indic_lang,
            input_style=style,
            confidence=0.95,
            explicit_requested_language=explicit_req,
            source=source,
        )

    # Pure punctuation / numbers / single ambiguous token
    if not latin_words or (len(latin_words) == 1 and latin_words[0] in _AMBIGUOUS_SHORT_TOKENS):
        return LanguageDetectionResult(
            detected_language="unknown",
            input_style="ambiguous",
            confidence=0.2,
            explicit_requested_language=explicit_req,
            source=source,
        )

    # Single-pass scoring across all romanized Indic languages and English vocabularies
    scores: dict[str, int] = {}
    eng_hits = 0
    med_hits = 0
    for w in latin_words:
        langs = _ROMANIZED_WORD_TO_LANGS.get(w)
        if langs is not None:
            for code in langs:
                scores[code] = scores.get(code, 0) + 1
        if w in _ENGLISH_STOPWORDS:
            eng_hits += 1
        if w in _ENGLISH_MEDICAL_WORDS:
            med_hits += 1

    if scores:
        best_code = ""
        best_hits = 0
        second_hits = 0
        for code, count in scores.items():
            if count > best_hits:
                second_hits = best_hits
                best_hits = count
                best_code = code
            elif count > second_hits:
                second_hits = count
        # Avoid tie ambiguity when only 1 weak hit exists alongside strong English
        is_tie = second_hits == best_hits
        if best_hits >= 2 or (best_hits == 1 and not is_tie and eng_hits <= 3):
            style = "mixed" if eng_hits >= 1 else "romanized"
            conf = 0.9 if best_hits >= 2 else 0.72
            return LanguageDetectionResult(
                detected_language=best_code,
                input_style=style,
                confidence=conf,
                explicit_requested_language=explicit_req,
                source=source,
            )

    if eng_hits >= 2 or med_hits >= 1 or len(latin_words) >= 3:
        if llm_detector is not None and eng_hits == 0 and med_hits == 0:
            llm_code = llm_detector(cleaned)
            if llm_code and llm_code in SUPPORTED_LANGUAGES and llm_code != "en":
                return LanguageDetectionResult(
                    detected_language=llm_code,
                    input_style="romanized",
                    confidence=0.75,
                    explicit_requested_language=explicit_req,
                    source=source,
                )
        return LanguageDetectionResult(
            detected_language="en",
            input_style="english",
            confidence=0.85 if (eng_hits >= 1 or med_hits >= 1) else 0.65,
            explicit_requested_language=explicit_req,
            source=source,
        )

    return LanguageDetectionResult(
        detected_language="unknown",
        input_style="ambiguous",
        confidence=0.3,
        explicit_requested_language=explicit_req,
        source=source,
    )


def get_saved_user_language(user_email: Optional[str]) -> Optional[str]:
    """Return normalized saved user language from MongoDB (with short TTL cache), or None."""
    if not user_email:
        return None
    normalized_email = user_email.strip().lower()
    cache_key = _user_lang_cache_key(normalized_email)
    hit, cached = _USER_LANG_CACHE.get(cache_key)
    if hit:
        return cached
    try:
        with track_duration("db"):
            user_doc = users_collection.find_one({"email": normalized_email}, {"language": 1})
        lang = normalize_language(user_doc["language"]) if user_doc and user_doc.get("language") else None
        _USER_LANG_CACHE.set(cache_key, lang)
        return lang
    except Exception:
        return None


def resolve_user_language(
    *,
    explicit_lang: Optional[str] = None,
    header_lang: Optional[str] = None,
    user_email: Optional[str] = None,
) -> str:
    """
    Resolve effective response language for non-chat endpoints (reports, skin, insights).
    Priority: explicit parameter -> X-User-Language header -> saved DB preference -> 'en'.
    """
    if explicit_lang and explicit_lang.strip():
        return normalize_language(explicit_lang)
    if header_lang and header_lang.strip():
        return normalize_language(header_lang)
    saved = get_saved_user_language(user_email)
    return saved or "en"


def resolve_chat_language(
    message: str,
    *,
    explicit_lang: Optional[str] = None,
    header_lang: Optional[str] = None,
    user_email: Optional[str] = None,
    conversation_lang: Optional[str] = None,
    source: Literal["text", "voice"] = "text",
    llm_detector: Optional[Callable[[str], Optional[str]]] = None,
) -> tuple[str, LanguageDetectionResult]:
    """
    Resolve chat response language using the exact priority rules:
    1. Explicit language request inside the current message (per-request override).
    2. Saved application language (explicit request param/header -> DB user.language).
    3. Automatic detection of the user's message language (if confident).
    4. Active conversation language from recent turns (for short/ambiguous follow-ups).
    5. Default 'en'.
    Never mutates the user's saved application language.
    """
    # Run fast deterministic detection first; avoid expensive LLM calls when a saved preference already exists
    detection = detect_message_language(message, source=source, llm_detector=None)

    if detection.explicit_requested_language:
        return detection.explicit_requested_language, detection

    saved_pref: Optional[str] = None
    if explicit_lang and explicit_lang.strip():
        saved_pref = normalize_language(explicit_lang)
    elif header_lang and header_lang.strip():
        saved_pref = normalize_language(header_lang)
    else:
        saved_pref = get_saved_user_language(user_email)

    if saved_pref:
        return saved_pref, detection

    if detection.detected_language == "unknown" and llm_detector is not None:
        detection = detect_message_language(message, source=source, llm_detector=llm_detector)
    elif (
        detection.detected_language == "en"
        and detection.input_style == "english"
        and detection.confidence < 0.75
        and llm_detector is not None
    ):
        detection = detect_message_language(message, source=source, llm_detector=llm_detector)

    if detection.detected_language != "unknown" and detection.confidence >= 0.6:
        return detection.detected_language, detection

    if conversation_lang and conversation_lang.strip():
        return normalize_language(conversation_lang), detection

    return "en", detection


def build_language_instruction(lang_code: str) -> str:
    """Shared LLM instruction enforcing natural, everyday selected-language output."""
    code = normalize_language(lang_code)
    eng_name, native_name = get_language_display(code)
    if code == "en":
        return (
            "LANGUAGE REQUIREMENT: Respond in simple, everyday English suitable for an ordinary person "
            "without medical training. Use short, clear sentences. Explain any essential medical term immediately."
        )
    return (
        f"LANGUAGE REQUIREMENT: You MUST write ALL explanations, summaries, descriptions, notes, "
        f"recommendations, precautions, follow-up questions, and disclaimers in natural, everyday "
        f"{eng_name} ({native_name}) script. Even if the user writes in English, romanized {eng_name}, "
        f"or a mix of English and {eng_name} (e.g., code-mixed messages), you MUST understand their intent "
        f"and respond naturally in {eng_name} script. Do NOT do literal word-by-word translation and do NOT mix "
        f"unnecessary English sentences into {eng_name}. Keep recognizable test abbreviations (such as HbA1c, TSH, LDL) "
        f"only where helpful, and immediately explain what they mean in simple {eng_name}."
    )
