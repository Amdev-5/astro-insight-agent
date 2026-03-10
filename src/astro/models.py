from pydantic import BaseModel, Field
from typing import Optional
from datetime import date, time


class UserProfile(BaseModel):
    name: str
    birth_date: str = Field(..., description="YYYY-MM-DD format")
    birth_time: Optional[str] = Field(None, description="HH:MM format")
    birth_place: Optional[str] = None
    preferred_language: str = "en"
    goals: Optional[list[str]] = None


class ChatRequest(BaseModel):
    session_id: str
    message: str
    user_profile: UserProfile


class ChatResponse(BaseModel):
    response: str
    zodiac: str
    moon_sign: Optional[str] = None
    context_used: list[str] = []
    retrieval_used: bool = False
    intent_detected: str = ""
    turn_number: int = 0
    confidence: float = 0.0


class IntentResult(BaseModel):
    intent: str
    needs_retrieval: bool
    retrieval_query: str = ""
    confidence: float = 0.0


class HealthResponse(BaseModel):
    status: str
    llm_provider: str
    chroma_status: str
    session_store: str
