from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import AuthenticatedUser, get_current_user
from app.models.entities import LLMCall
from app.schemas.chat import CapabilitiesResponse, ModelUsageSummary, UsageResponse

router = APIRouter(tags=["usage"])


@router.get("/api/usage", response_model=UsageResponse)
def get_usage(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UsageResponse:
    """Return today's and all-time token usage per model for the authenticated user."""
    uid = current_user.uid
    today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)

    today_rows = db.execute(
        select(
            LLMCall.model,
            func.count(LLMCall.id),
            func.coalesce(func.sum(LLMCall.input_tokens), 0),
            func.coalesce(func.sum(LLMCall.output_tokens), 0),
        )
        .where(LLMCall.user_id == uid, LLMCall.created_at >= today_start)
        .group_by(LLMCall.model)
    ).all()

    all_rows = db.execute(
        select(
            LLMCall.model,
            func.count(LLMCall.id),
            func.coalesce(func.sum(LLMCall.input_tokens), 0),
            func.coalesce(func.sum(LLMCall.output_tokens), 0),
        )
        .where(LLMCall.user_id == uid)
        .group_by(LLMCall.model)
    ).all()

    return UsageResponse(
        today=[
            ModelUsageSummary(
                model=r[0], calls=int(r[1]), input_tokens=int(r[2]), output_tokens=int(r[3])
            )
            for r in today_rows
        ],
        all_time=[
            ModelUsageSummary(
                model=r[0], calls=int(r[1]), input_tokens=int(r[2]), output_tokens=int(r[3])
            )
            for r in all_rows
        ],
    )


@router.get("/api/capabilities", response_model=CapabilitiesResponse)
def get_capabilities(
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> CapabilitiesResponse:
    """Return integration availability and verified model status without secrets."""
    verified_models: dict[str, bool] = getattr(request.app.state, "verified_models", {})
    return CapabilitiesResponse(
        groq_configured=bool(settings.groq_api_key),
        tavily_configured=bool(settings.tavily_api_key),
        models=verified_models,
        primary_model=settings.groq_model,
        fast_model=settings.groq_fast_model,
    )
