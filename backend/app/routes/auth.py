from fastapi import APIRouter, Depends
from typing import Optional
from pydantic import BaseModel

from app.database.db import users_collection
from app.utils.security import hash_password, verify_password
from app.utils.jwt_handler import create_token
from app.utils.auth_middleware import verify_token

router = APIRouter()

# ------------------------
# MODELS
# ------------------------

class SignupModel(BaseModel):
    name: str
    email: str
    password: str

class LoginModel(BaseModel):
    email: str
    password: str

class ResetPasswordModel(BaseModel):
    email: str
    password: str

class UpdateLanguageModel(BaseModel):
    language: str
    email: Optional[str] = None

# ------------------------
# SIGNUP
# ------------------------

@router.post("/signup")
async def signup(data: SignupModel):
    existing_user = users_collection.find_one({"email": data.email})
    if existing_user:
        return {
            "success": False,
            "message": "User already exists"
        }

    hashed_password = hash_password(data.password)
    user = {
        "name": data.name,
        "email": data.email,
        "password": hashed_password,
    }

    result = users_collection.insert_one(user)
    token = create_token({"email": data.email})

    return {
        "success": True,
        "token": token,
        "user": {
            "id": str(result.inserted_id),
            "name": data.name,
            "email": data.email,
        }
    }

# ------------------------
# LOGIN
# ------------------------

@router.post("/login")
async def login(data: LoginModel):
    user = users_collection.find_one({"email": data.email})
    if not user:
        return {
            "success": False,
            "message": "Invalid credentials"
        }

    valid_password = verify_password(data.password, user["password"])
    if not valid_password:
        return {
            "success": False,
            "message": "Invalid credentials"
        }

    token = create_token({"email": user["email"]})

    return {
        "success": True,
        "token": token,
        "user": {
            "id": str(user.get("_id", user["email"])),
            "name": user["name"],
            "email": user["email"],
        }
    }

# ------------------------
# RESET PASSWORD
# ------------------------

@router.post("/reset-password")
async def reset_password(data: ResetPasswordModel):
    user = users_collection.find_one({"email": data.email})
    if not user:
        return {
            "success": False,
            "message": "User with this email not found"
        }

    hashed = hash_password(data.password)
    users_collection.update_one(
        {"email": data.email},
        {"$set": {"password": hashed}}
    )

    return {
        "success": True,
        "message": "Password reset successfully"
    }

# ------------------------
# UPDATE LANGUAGE
# ------------------------

@router.post("/update-language")
async def update_language(data: UpdateLanguageModel):
    if data.email:
        users_collection.update_one(
            {"email": data.email},
            {"$set": {"language": data.language}}
        )
    return {
        "success": True,
        "message": "Language preference updated successfully"
    }

# ------------------------
# GET PROFILE
# ------------------------

@router.get("/profile")
async def get_profile(user: dict = Depends(verify_token)):
    user_record = users_collection.find_one({"email": user["email"]}, {"password": 0})
    if not user_record:
        return {
            "success": False,
            "message": "User not found"
        }
    user_record["_id"] = str(user_record.get("_id", ""))
    return {
        "success": True,
        "user": user_record
    }
