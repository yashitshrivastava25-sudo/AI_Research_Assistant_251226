from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import AuthenticatedUser, get_current_user
from app.llm.base import LLMProvider
from app.llm.factory import get_llm_provider
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import VectorStore
from app.schemas.chat import (
    ConversationCreate,
    ConversationResponse,
    ConversationUpdate,
    MessageCreate,
    MessageResponse,
)
from app.services import chat_service, rag_service

router = APIRouter(tags=["chat"])


@router.get("/api/conversations", response_model=list[ConversationResponse])
def get_conversations(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationResponse]:
    return chat_service.list_conversations(db, current_user.uid)


@router.post(
    "/api/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    body: ConversationCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    return chat_service.create_conversation(
        db=db,
        user_id=current_user.uid,
        email=current_user.email,
        name=current_user.name,
        title=body.title,
        mode=body.mode,
    )


@router.patch("/api/conversations/{conversation_id}", response_model=ConversationResponse)
def update_conversation(
    conversation_id: str,
    body: ConversationUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    return chat_service.rename_conversation(db, current_user.uid, conversation_id, body.title)


@router.delete("/api/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    chat_service.delete_conversation(db, current_user.uid, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/conversations/{conversation_id}/messages", response_model=list[MessageResponse])
def get_messages(
    conversation_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MessageResponse]:
    return chat_service.list_messages(db, current_user.uid, conversation_id)


@router.post("/api/conversations/{conversation_id}/messages")
async def post_message(
    conversation_id: str,
    body: MessageCreate,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    llm: LLMProvider = Depends(get_llm_provider),
    embedder: EmbeddingProvider = Depends(rag_service.get_embedding_provider),
    vector_store: VectorStore = Depends(rag_service.get_vector_store),
) -> StreamingResponse:
    generator = chat_service.stream_chat_reply(
        db=db,
        llm=llm,
        settings=settings,
        user_id=current_user.uid,
        conversation_id=conversation_id,
        user_content=body.content,
        embedder=embedder,
        vector_store=vector_store,
    )
    return StreamingResponse(generator, media_type="text/event-stream")
