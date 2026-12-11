from jose import jwt
import os

from app.config.settings import load_backend_env

load_backend_env()

SECRET_KEY = os.getenv("JWT_SECRET")

ALGORITHM = "HS256"

def create_token(data: dict):

    return jwt.encode(
        data,
        SECRET_KEY,
        algorithm=ALGORITHM
    )