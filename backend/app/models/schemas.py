from pydantic import BaseModel
from typing import Optional, List, Dict, Any

class GenericResponse(BaseModel):
    success: bool
    message: Optional[str] = None
    data: Optional[Any] = None

class ChatRequestSchema(BaseModel):
    user_id: str
    message: str
    language: Optional[str] = "en"

class AppointmentCreateSchema(BaseModel):
    doctor: str
    date: str
    time: str

