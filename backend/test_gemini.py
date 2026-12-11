from app.config.settings import get_gemini_api_key
from app.services.gemini_service import generate_text, get_model_chain


def main() -> None:
    api_key = get_gemini_api_key()
    print(f"GEMINI_API_KEY configured: {bool(api_key)} (length={len(api_key)})")
    print(f"Model chain: {get_model_chain()}")

    print("Testing Gemini Interactions API via generate_text...")
    response = generate_text("Reply with a short confirmation that MediCare AI Gemini integration works.")
    print(f"Response: {response}")


if __name__ == "__main__":
    main()
