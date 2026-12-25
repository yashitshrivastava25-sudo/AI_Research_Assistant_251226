from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import AuthenticatedUser, get_current_user
from app.llm.base import LLMProvider
from app.llm.factory import get_llm_provider
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import VectorStore
from app.schemas.research import (
    ResearchApproveRequest,
    ResearchCreateRequest,
    ResearchPlanUpdateRequest,
    ResearchTaskDetailResponse,
    ResearchTaskResponse,
)
from app.services import rag_service, research_service

router = APIRouter(tags=["research"])


@router.get("/api/research", response_model=list[ResearchTaskResponse])
def list_research(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ResearchTaskResponse]:
    return research_service.list_research_tasks(db, current_user.uid)


@router.post(
    "/api/research",
    response_model=ResearchTaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_research(
    body: ResearchCreateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResearchTaskResponse:
    return research_service.create_research_task(
        db=db,
        settings=settings,
        user_id=current_user.uid,
        email=current_user.email,
        name=current_user.name,
        objective=body.objective,
        use_documents=body.use_documents,
        use_web=body.use_web,
    )


@router.get("/api/research/{task_id}", response_model=ResearchTaskDetailResponse)
def get_research(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchTaskDetailResponse:
    return research_service.get_research_detail(db, current_user.uid, task_id)


@router.post("/api/research/{task_id}/plan", response_model=ResearchTaskResponse)
async def plan_research(
    task_id: str,
    body: ResearchPlanUpdateRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    llm: LLMProvider = Depends(get_llm_provider),
) -> ResearchTaskResponse:
    if body is not None and body.plan is not None:
        return research_service.update_research_plan(db, current_user.uid, task_id, body.plan)
    return await research_service.plan_research_task(db, llm, settings, current_user.uid, task_id)


@router.post("/api/research/{task_id}/run", response_model=ResearchTaskResponse)
async def run_research(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    llm: LLMProvider = Depends(get_llm_provider),
    embedder: EmbeddingProvider = Depends(rag_service.get_embedding_provider),
    vector_store: VectorStore = Depends(rag_service.get_vector_store),
) -> ResearchTaskResponse:
    return await research_service.execute_research_task(
        db=db,
        settings=settings,
        llm=llm,
        embedder=embedder,
        vector_store=vector_store,
        user_id=current_user.uid,
        task_id=task_id,
    )


@router.post("/api/research/{task_id}/pause", response_model=ResearchTaskResponse)
def pause_research(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchTaskResponse:
    return research_service.pause_task(db, current_user.uid, task_id)


@router.post("/api/research/{task_id}/cancel", response_model=ResearchTaskResponse)
def cancel_research(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchTaskResponse:
    return research_service.cancel_task(db, current_user.uid, task_id)


@router.post("/api/research/{task_id}/retry", response_model=ResearchTaskResponse)
async def retry_research(
    task_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    llm: LLMProvider = Depends(get_llm_provider),
    embedder: EmbeddingProvider = Depends(rag_service.get_embedding_provider),
    vector_store: VectorStore = Depends(rag_service.get_vector_store),
) -> ResearchTaskResponse:
    return await research_service.execute_research_task(
        db=db,
        settings=settings,
        llm=llm,
        embedder=embedder,
        vector_store=vector_store,
        user_id=current_user.uid,
        task_id=task_id,
    )


@router.post("/api/research/{task_id}/approve", response_model=ResearchTaskResponse)
async def approve_research(
    task_id: str,
    body: ResearchApproveRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    llm: LLMProvider = Depends(get_llm_provider),
    embedder: EmbeddingProvider = Depends(rag_service.get_embedding_provider),
    vector_store: VectorStore = Depends(rag_service.get_vector_store),
) -> ResearchTaskResponse:
    if not body.approved:
        return research_service.cancel_task(db, current_user.uid, task_id)
    return await research_service.execute_research_task(
        db=db,
        settings=settings,
        llm=llm,
        embedder=embedder,
        vector_store=vector_store,
        user_id=current_user.uid,
        task_id=task_id,
        approval_granted=True,
    )


@router.get("/api/research/{task_id}/events")
async def stream_events(
    task_id: str,
    after_sequence: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    gen = research_service.stream_task_events(
        db=db,
        user_id=current_user.uid,
        task_id=task_id,
        after_sequence=after_sequence,
    )
    return StreamingResponse(gen, media_type="text/event-stream")
