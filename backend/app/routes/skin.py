from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Depends
)
import os
import shutil
import json

from app.services.skin_analysis_service import (
    analyze_skin_image
)
from app.services.skin_history_service import (
    save_skin_analysis,
    get_skin_history
)
from app.utils.serializer import (
    serialize_list
)
from app.utils.auth_middleware import (
    verify_token
)

router = APIRouter()

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

@router.post("/analyze")
async def analyze_skin(
    file: UploadFile = File(...),
    user = Depends(verify_token)
):
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    file_path = f"{UPLOAD_DIR}/{file.filename}"
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        analysis_str = analyze_skin_image(file_path)

        try:
            analysis = json.loads(analysis_str)
        except Exception:
            analysis = {
                "condition": "General Observation",
                "confidence": 0.0,
                "severity": "Medium",
                "recommendation": analysis_str
            }

        save_skin_analysis(
            user.get("email", "demo-user"),
            file_path,
            analysis
        )

        return {
            "success": True,
            "analysis": analysis,
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {
            "success": False,
            "message": str(e) or "Failed to analyze skin image. Please try again."
        }
    finally:
        # Clean up temporary uploaded file
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass

@router.get("/history")
async def get_history(user=Depends(verify_token)):
    history = get_skin_history(user.get("email", "demo-user"))
    serialized = serialize_list(history)
    return {
        "success": True,
        "data": serialized
    }
