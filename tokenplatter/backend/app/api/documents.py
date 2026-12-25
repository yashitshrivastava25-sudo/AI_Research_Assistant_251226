from fastapi import APIRouter, Depends, File, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import AuthenticatedUser, get_current_user
from app.llm.base import LLMProvider
from app.llm.factory import get_llm_provider
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import VectorStore
from app.schemas.documents import (
    DocumentDetailResponse,
    DocumentResponse,
    SearchRequest,
    SearchResponse,
)
from app.services import rag_service

router = APIRouter(tags=["documents"])


@router.get("/api/documents", response_model=list[DocumentResponse])
def list_documents(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    return rag_service.list_documents(db, current_user.uid)


@router.post(
    "/api/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    embedder: EmbeddingProvider = Depends(rag_service.get_embedding_provider),
    vector_store: VectorStore = Depends(rag_service.get_vector_store),
) -> DocumentResponse:
    raw_bytes = await file.read()
    return await rag_service.ingest_document(
        db=db,
        settings=settings,
        embedder=embedder,
        vector_store=vector_store,
        user_id=current_user.uid,
        email=current_user.email,
        name=current_user.name,
        filename=file.filename or "document",
        content_type=file.content_type,
        raw_bytes=raw_bytes,
    )


@router.get("/api/documents/{document_id}", response_model=DocumentDetailResponse)
def get_document(
    document_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    return rag_service.get_document_detail(db, current_user.uid, document_id)


@router.post("/api/documents/{document_id}/reindex", response_model=DocumentResponse)
async def reindex_document(
    document_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    embedder: EmbeddingProvider = Depends(rag_service.get_embedding_provider),
    vector_store: VectorStore = Depends(rag_service.get_vector_store),
) -> DocumentResponse:
    return await rag_service.reindex_document(
        db=db,
        settings=settings,
        embedder=embedder,
        vector_store=vector_store,
        user_id=current_user.uid,
        document_id=document_id,
    )


@router.delete("/api/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    vector_store: VectorStore = Depends(rag_service.get_vector_store),
) -> Response:
    await rag_service.delete_document(
        db=db,
        settings=settings,
        vector_store=vector_store,
        user_id=current_user.uid,
        document_id=document_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/api/search", response_model=SearchResponse)
async def search_documents(
    body: SearchRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    embedder: EmbeddingProvider = Depends(rag_service.get_embedding_provider),
    vector_store: VectorStore = Depends(rag_service.get_vector_store),
    llm: LLMProvider = Depends(get_llm_provider),
) -> SearchResponse:
    return await rag_service.search_documents(
        db=db,
        settings=settings,
        embedder=embedder,
        vector_store=vector_store,
        user_id=current_user.uid,
        query=body.query,
        top_k=body.top_k,
        min_score=body.min_score,
        document_id=body.document_id,
        llm=llm,
    )
