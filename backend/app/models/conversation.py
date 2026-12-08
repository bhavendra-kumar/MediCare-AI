from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class ConversationMessage(BaseModel):
    user_id: str
    user_message: str
    ai_response: str
    language: Optional[str] = "en"
    timestamp: Optional[datetime] = None

