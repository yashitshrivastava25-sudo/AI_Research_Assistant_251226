from functools import lru_cache

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.llm.groq_provider import GroqProvider
from app.llm.rate_limiter import ModelRateLimiter


@lru_cache
def get_rate_limiter() -> ModelRateLimiter:
    """Return shared per-model rate limiter."""
    return ModelRateLimiter(settings=get_settings(), session_factory=SessionLocal)


@lru_cache
def get_llm_provider() -> GroqProvider:
    """Return shared Groq LLMProvider instance."""
    return GroqProvider(
        settings=get_settings(),
        rate_limiter=get_rate_limiter(),
        session_factory=SessionLocal,
    )
