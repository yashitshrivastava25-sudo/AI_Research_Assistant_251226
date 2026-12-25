from typing import Any, Literal

from pydantic import BaseModel, Field


class SettingsResponse(BaseModel):
    theme: Literal["dark", "light"]
    reasoning_effort: Literal["low", "medium", "high"]
    temperature: float
    chunk_size: int
    chunk_overlap: int
    top_k: int
    min_score: float
    route_models: dict[str, str]


class SettingsUpdateRequest(BaseModel):
    theme: Literal["dark", "light"] = "dark"
    reasoning_effort: Literal["low", "medium", "high"] = "medium"
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    chunk_size: int = Field(default=1400, ge=200, le=4000)
    chunk_overlap: int = Field(default=200, ge=0, le=1000)
    top_k: int = Field(default=4, ge=1, le=20)
    min_score: float = Field(default=0.35, ge=0.0, le=1.0)
    route_models: dict[str, Any] = Field(default_factory=dict)


class DeleteDataResponse(BaseModel):
    deleted: bool
    message: str
