from app.services.gemini_service import generate_text


def analyze_medical_report(report_text: str) -> str:
    prompt = f"""
    You are MediCare AI.

    Analyze this medical report carefully.

    Report Data:
    {report_text}

    Give:
    1. Summary
    2. Abnormal values
    3. Health risks
    4. Recommendations
    5. When to consult doctor

    Keep response simple and safe.
    """

    return generate_text(prompt)
