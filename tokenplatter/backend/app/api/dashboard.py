from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AuthenticatedUser, get_current_user
from app.models.entities import (
    Conversation,
    Document,
    LLMCall,
    Report,
    ResearchTask,
    User,
)
from app.schemas.dashboard import DashboardCounts, DashboardResponse, ModelUsageToday

router = APIRouter(tags=["dashboard"])


def _ensure_user(db: Session, current_user: AuthenticatedUser) -> None:
    """Create or update the authenticated user record in PostgreSQL."""
    user = db.get(User, current_user.uid)
    if user is None:
        user = User(
            id=current_user.uid,
            email=current_user.email,
            display_name=current_user.name,
            picture_url=current_user.picture,
        )
        db.add(user)
        db.commit()


@router.get("/api/dashboard", response_model=DashboardResponse)
def get_dashboard(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardResponse:
    """Return real dashboard counts and today's token usage for the authenticated user."""
    _ensure_user(db, current_user)
    uid = current_user.uid

    total_tasks = db.scalar(
        select(func.count()).select_from(ResearchTask).where(ResearchTask.user_id == uid)
    ) or 0
    completed_tasks = db.scalar(
        select(func.count())
        .select_from(ResearchTask)
        .where(ResearchTask.user_id == uid, ResearchTask.status == "completed")
    ) or 0
    documents = db.scalar(
        select(func.count()).select_from(Document).where(Document.user_id == uid)
    ) or 0
    reports = db.scalar(
        select(func.count()).select_from(Report).where(Report.user_id == uid)
    ) or 0
    conversations = db.scalar(
        select(func.count()).select_from(Conversation).where(Conversation.user_id == uid)
    ) or 0

    today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    usage_rows = db.execute(
        select(
            LLMCall.model,
            func.coalesce(func.sum(LLMCall.input_tokens), 0),
            func.coalesce(func.sum(LLMCall.output_tokens), 0),
        )
        .where(LLMCall.user_id == uid, LLMCall.created_at >= today_start)
        .group_by(LLMCall.model)
    ).all()

    tokens_today = [
        ModelUsageToday(model=row[0], input_tokens=int(row[1]), output_tokens=int(row[2]))
        for row in usage_rows
    ]

    return DashboardResponse(
        user_email=current_user.email,
        user_name=current_user.name,
        counts=DashboardCounts(
            total_tasks=total_tasks,
            completed_tasks=completed_tasks,
            documents=documents,
            reports=reports,
            conversations=conversations,
        ),
        tokens_today=tokens_today,
    )
