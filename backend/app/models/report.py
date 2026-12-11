from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class ReportCreate(BaseModel):
    user_id: str
    file_url: str
    analysis: str
    filename: Optional[str] = None
    created_at: Optional[datetime] = None

class ReportResponse(BaseModel):
    id: Optional[str] = None
    filename: Optional[str] = None
    file_url: str
    analysis: str
    created_at: Optional[str] = None

