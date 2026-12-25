import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import AuthenticatedUser, get_current_user
from app.models.entities import (
    AgentExecution,
    Chunk,
    Conversation,
    Document,
    Event,
    LLMCall,
    Message,
    Report,
    ResearchTask,
    Source,
    ToolExecution,
    UserSettings,
)
from app.rag.vector_store import VectorStore
from app.schemas.settings import DeleteDataResponse, SettingsResponse, SettingsUpdateRequest
from app.services import rag_service
from app.services.chat_service import ensure_user_record

router = APIRouter(tags=["settings"])


def _get_or_create_settings(
    db: Session, user: AuthenticatedUser, app_settings: Settings
) -> UserSettings:
    ensure_user_record(db, user.uid, user.email, user.name)
    row = db.scalar(select(UserSettings).where(UserSettings.user_id == user.uid))
    if row is None:
        row = UserSettings(
            user_id=user.uid,
            theme="dark",
            reasoning_effort="medium",
            temperature=0.2,
            chunk_size=1400,
            chunk_overlap=200,
            top_k=4,
            min_score=0.35,
            route_models={
                "planner": app_settings.groq_fast_model,
                "research": app_settings.groq_fast_model,
                "analysis": app_settings.groq_model,
                "verification": app_settings.groq_model,
                "report": app_settings.groq_model,
            },
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _to_response(row: UserSettings) -> SettingsResponse:
    theme_val = "light" if row.theme == "light" else "dark"
    effort_val = (
        row.reasoning_effort
        if row.reasoning_effort in ("low", "medium", "high")
        else "medium"
    )
    return SettingsResponse(
        theme=theme_val,  # type: ignore[arg-type]
        reasoning_effort=effort_val,  # type: ignore[arg-type]
        temperature=row.temperature,
        chunk_size=row.chunk_size,
        chunk_overlap=row.chunk_overlap,
        top_k=row.top_k,
        min_score=row.min_score,
        route_models={str(k): str(v) for k, v in (row.route_models or {}).items()},
    )


@router.get("/api/settings", response_model=SettingsResponse)
def get_user_settings(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    app_settings: Settings = Depends(get_settings),
) -> SettingsResponse:
    row = _get_or_create_settings(db, current_user, app_settings)
    return _to_response(row)


@router.put("/api/settings", response_model=SettingsResponse)
def update_user_settings(
    body: SettingsUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    app_settings: Settings = Depends(get_settings),
) -> SettingsResponse:
    row = _get_or_create_settings(db, current_user, app_settings)
    row.theme = body.theme
    row.reasoning_effort = body.reasoning_effort
    row.temperature = body.temperature
    row.chunk_size = body.chunk_size
    row.chunk_overlap = body.chunk_overlap
    row.top_k = body.top_k
    row.min_score = body.min_score
    row.route_models = {str(k): str(v) for k, v in body.route_models.items()}
    db.commit()
    db.refresh(row)
    return _to_response(row)


@router.delete("/api/data", response_model=DeleteDataResponse)
async def delete_all_user_data(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    app_settings: Settings = Depends(get_settings),
    vector_store: VectorStore = Depends(rag_service.get_vector_store),
) -> DeleteDataResponse:
    """Delete all owned user data across PostgreSQL, ChromaDB, and local uploads."""
    uid = current_user.uid
    upload_root = Path(app_settings.upload_dir).resolve()

    docs = db.scalars(select(Document).where(Document.user_id == uid)).all()
    for doc in docs:
        try:
            await asyncio.to_thread(vector_store.delete_document_vectors, uid, doc.id, None)
        except Exception:
            pass
        file_path = upload_root / doc.stored_name
        if file_path.exists():
            await asyncio.to_thread(file_path.unlink)

    for model_cls in (
        Source,
        Event,
        Report,
        LLMCall,
        ToolExecution,
        AgentExecution,
        ResearchTask,
        Message,
        Conversation,
        Chunk,
        Document,
    ):
        rows = db.scalars(select(model_cls).where(model_cls.user_id == uid)).all()
        for r in rows:
            db.delete(r)

    db.commit()
    return DeleteDataResponse(deleted=True, message="All your workspace data has been deleted.")
