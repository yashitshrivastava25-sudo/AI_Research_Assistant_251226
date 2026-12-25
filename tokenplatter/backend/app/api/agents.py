from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import AuthenticatedUser, get_current_user
from app.schemas.research import AgentActivityResponse
from app.services import research_service

router = APIRouter(tags=["agents"])


@router.get("/api/agents/activity", response_model=AgentActivityResponse)
def get_agents_activity(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AgentActivityResponse:
    return research_service.get_agent_activity(db, settings, current_user.uid)
