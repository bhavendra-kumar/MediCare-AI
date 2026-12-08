import os
import json

from google.cloud import vision
from google.oauth2 import service_account

# Load credentials from file specified in GOOGLE_APPLICATION_CREDENTIALS
credentials_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "google-credentials.json")

# Look in multiple candidate locations
base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
candidate_paths = [
    credentials_path,
    os.path.join(base_dir, credentials_path),
    os.path.join(os.getcwd(), credentials_path),
    os.path.join(os.getcwd(), "backend", credentials_path)
]

resolved_path = None
for cp in candidate_paths:
    if os.path.exists(cp):
        resolved_path = cp
        break

client = None
if resolved_path:
    try:
        credentials = service_account.Credentials.from_service_account_file(resolved_path)
        client = vision.ImageAnnotatorClient(credentials=credentials)
    except Exception as e:
        print(f"Failed to load Google Cloud Vision credentials from {resolved_path}: {e}")
else:
    # Fallback to env var if file doesn't exist
    credentials_info = os.getenv("GOOGLE_CREDENTIALS_JSON")
    if credentials_info:
        try:
            credentials_info = json.loads(credentials_info)
            credentials = service_account.Credentials.from_service_account_info(credentials_info)
            client = vision.ImageAnnotatorClient(credentials=credentials)
        except Exception as e:
            print(f"Failed to load Google Cloud Vision from GOOGLE_CREDENTIALS_JSON: {e}")
    else:
        print("Note: Google Cloud Vision credentials file not found; will use Gemini Vision for OCR.")

def extract_text_from_image(image_path: str) -> str:
    """
    Extracts text from medical report images using Google Cloud Vision if available,
    falling back cleanly to multimodal Gemini Vision OCR when billing/credentials are unavailable.
    """
    # 1. Try Google Cloud Vision
    if client:
        try:
            with open(image_path, "rb") as image_file:
                content = image_file.read()

            image = vision.Image(content=content)
            response = client.text_detection(image=image)

            if response.error.message:
                print(f"Cloud Vision API notice: {response.error.message}, using Gemini Vision OCR fallback")
            elif response.text_annotations:
                return response.text_annotations[0].description
        except Exception as e:
            print(f"Cloud Vision OCR failed ({e}); switching to Gemini Vision OCR fallback")

    # 2. Resilient Gemini Vision OCR Fallback
    try:
        from PIL import Image
        from app.services.gemini_service import model

        img = Image.open(image_path)
        prompt = (
            "You are an expert OCR engine for medical documents. "
            "Extract and transcribe all readable text, lab test names, numeric values, units, reference ranges, "
            "and doctor notes from this medical report image exactly as shown. Return the plain transcribed text."
        )
        response = model.generate_content([prompt, img])
        return response.text.strip() if response and response.text else ""
    except Exception as gemini_err:
        print(f"Gemini OCR fallback error: {gemini_err}")
        return ""
