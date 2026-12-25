from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str = Field(default="New Chat", min_length=1, max_length=255)
    mode: Literal["knowledge", "research"] = "knowledge"


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class ConversationResponse(BaseModel):
    id: str
    title: str
    mode: str
    created_at: datetime
    updated_at: datetime


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=16000)


class MessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    citations: list[dict[str, Any]] | None = None
    created_at: datetime


class ModelUsageSummary(BaseModel):
    model: str
    calls: int
    input_tokens: int
    output_tokens: int


class UsageResponse(BaseModel):
    today: list[ModelUsageSummary]
    all_time: list[ModelUsageSummary]


class CapabilitiesResponse(BaseModel):
    groq_configured: bool
    tavily_configured: bool
    models: dict[str, bool]
    primary_model: str
    fast_model: str
