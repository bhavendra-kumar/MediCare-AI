UNSAFE_PHRASES = {
    "you definitely have": "you may have",
    "you certainly have": "you may have",
    "this is definitely": "this may be",
    "100% sure": "possibly",
    "confirmed diagnosis": "possible condition",
}

_UNSAFE_REPLACEMENTS: tuple[tuple[str, str], ...] = tuple(UNSAFE_PHRASES.items())


def filter_ai_response(response: str) -> str:
    if not response:
        return response
    safe_response = response
    for unsafe, safe in _UNSAFE_REPLACEMENTS:
        if unsafe in safe_response:
            safe_response = safe_response.replace(unsafe, safe)
    return safe_response