import json
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.llm.base import ChatMessageInput, LLMProvider, LLMRequest
from app.llm.rate_limiter import estimate_tokens
from app.models.entities import Conversation, Message, User
from app.rag.citations import validate_and_strip_citations
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import VectorStore
from app.schemas.chat import ConversationResponse, MessageResponse


def ensure_user_record(db: Session, uid: str, email: str, name: str | None) -> None:
    """Ensure user row exists before writing owned records."""
    if db.get(User, uid) is None:
        db.add(User(id=uid, email=email, display_name=name))
        db.commit()


def list_conversations(db: Session, user_id: str) -> list[ConversationResponse]:
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == user_id)
        .order_by(desc(Conversation.updated_at))
    ).all()
    return [
        ConversationResponse(
            id=r.id,
            title=r.title,
            mode=r.mode,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


def create_conversation(
    db: Session, user_id: str, email: str, name: str | None, title: str, mode: str
) -> ConversationResponse:
    ensure_user_record(db, user_id, email, name)
    conv = Conversation(user_id=user_id, title=title, mode=mode)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationResponse(
        id=conv.id,
        title=conv.title,
        mode=conv.mode,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


def get_owned_conversation(db: Session, user_id: str, conversation_id: str) -> Conversation:
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id
        )
    )
    if conv is None:
        raise AppError(
            code="NOT_FOUND",
            message="Conversation not found.",
            status_code=404,
        )
    return conv


def rename_conversation(
    db: Session, user_id: str, conversation_id: str, title: str
) -> ConversationResponse:
    conv = get_owned_conversation(db, user_id, conversation_id)
    conv.title = title
    db.commit()
    db.refresh(conv)
    return ConversationResponse(
        id=conv.id,
        title=conv.title,
        mode=conv.mode,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


def delete_conversation(db: Session, user_id: str, conversation_id: str) -> None:
    conv = get_owned_conversation(db, user_id, conversation_id)
    db.delete(conv)
    db.commit()


def list_messages(db: Session, user_id: str, conversation_id: str) -> list[MessageResponse]:
    get_owned_conversation(db, user_id, conversation_id)
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.user_id == user_id)
        .order_by(asc(Message.created_at))
    ).all()
    return [
        MessageResponse(
            id=r.id,
            conversation_id=r.conversation_id,
            role=r.role,
            content=r.content,
            citations=r.citations,
            created_at=r.created_at,
        )
        for r in rows
    ]


def _build_prompt_messages(
    history: list[Message],
    summary: str | None,
    max_budget_tokens: int,
) -> list[ChatMessageInput]:
    """Keep recent messages + optional summary within the token budget."""
    system_prompt = (
        "You are TokenPlatter.ai, a helpful and honest autonomous research assistant. "
        "Do not invent sources, citations, or facts you do not know."
    )
    if summary:
        system_prompt += f"\n\nConversation summary:\n{summary}"

    used = estimate_tokens(system_prompt)
    selected: list[ChatMessageInput] = []
    for msg in reversed(history):
        role = msg.role if msg.role in ("user", "assistant") else "user"
        msg_tokens = estimate_tokens(msg.content) + 4
        if used + msg_tokens > max_budget_tokens:
            break
        used += msg_tokens
        selected.append(ChatMessageInput(role=role, content=msg.content))  # type: ignore[arg-type]

    selected.reverse()
    return [ChatMessageInput(role="system", content=system_prompt), *selected]


def _sse_event(event_type: str, sequence: int, data: dict[str, object]) -> str:
    payload = {"type": event_type, "sequence": sequence, **data}
    return f"event: {event_type}\ndata: {json.dumps(payload)}\n\n"


async def stream_chat_reply(
    db: Session,
    llm: LLMProvider,
    settings: Settings,
    user_id: str,
    conversation_id: str,
    user_content: str,
    embedder: EmbeddingProvider | None = None,
    vector_store: VectorStore | None = None,
) -> AsyncIterator[str]:
    """Persist user message, stream assistant reply via SSE, and save assistant message."""
    from app.services import rag_service

    conv = get_owned_conversation(db, user_id, conversation_id)

    user_msg = Message(
        user_id=user_id,
        conversation_id=conversation_id,
        role="user",
        content=user_content,
    )
    db.add(user_msg)
    db.commit()

    history = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.user_id == user_id)
            .order_by(asc(Message.created_at))
        ).all()
    )

    candidate_citations: list[dict[str, Any]] = []
    rag_context_block = ""
    if conv.mode == "knowledge" and embedder is not None and vector_store is not None:
        recent_ctx = "\n".join(f"{m.role}: {m.content[:200]}" for m in history[-4:-1])
        search_res = await rag_service.search_documents(
            db=db,
            settings=settings,
            embedder=embedder,
            vector_store=vector_store,
            user_id=user_id,
            query=user_content,
            top_k=4,
            min_score=0.35,
            llm=llm,
            history_context=recent_ctx,
        )
        if not search_res.hits:
            not_found_text = "I could not find this in your documents."
            assistant_msg = Message(
                user_id=user_id,
                conversation_id=conversation_id,
                role="assistant",
                content=not_found_text,
                citations=[],
            )
            db.add(assistant_msg)
            db.commit()
            db.refresh(assistant_msg)
            yield _sse_event("token", 1, {"delta": not_found_text})
            yield _sse_event(
                "done",
                2,
                {
                    "message_id": assistant_msg.id,
                    "citations": [],
                    "unknown_markers": [],
                },
            )
            return

        numbered_lines: list[str] = []
        for hit in search_res.hits:
            candidate_citations.append(hit.model_dump())
            page_str = f" (p. {hit.page})" if hit.page else ""
            numbered_lines.append(
                f"[{hit.index}] {hit.document_name}{page_str} (score {hit.score}):\n{hit.excerpt}"
            )
        rag_context_block = (
            "\n\nUse ONLY the following numbered document excerpts to answer. "
            "Cite sources with markers like [1]. If the answer is not in the excerpts, "
            'say "I could not find this in your documents."\n\n'
            + "\n\n".join(numbered_lines)
        )

    budget = max(1000, settings.max_request_tokens - 1500 - estimate_tokens(rag_context_block))
    prompt_messages = _build_prompt_messages(history, conv.summary, budget)
    if rag_context_block:
        prompt_messages[0] = ChatMessageInput(
            role="system",
            content=prompt_messages[0].content + rag_context_block,
        )

    request = LLMRequest(
        user_id=user_id,
        messages=prompt_messages,
        model=settings.groq_model,
        max_completion_tokens=1024,
        temperature=0.2,
        reasoning_effort="medium",
        priority="chat",
    )

    seq = 0
    full_reply: list[str] = []
    try:
        async for chunk in llm.stream_text(request):
            if chunk.rate_limit_reset_at:
                seq += 1
                yield _sse_event(
                    "rate_limit_wait",
                    seq,
                    {"message": "Waiting for rate limit", "reset_at": chunk.rate_limit_reset_at},
                )
            if chunk.delta:
                full_reply.append(chunk.delta)
                seq += 1
                yield _sse_event("token", seq, {"delta": chunk.delta})
            if chunk.done and chunk.response is not None:
                raw_text = chunk.response.content or "".join(full_reply)
                cleaned_text, used_citations, unknown_markers = (
                    validate_and_strip_citations(raw_text, candidate_citations)
                    if candidate_citations
                    else (raw_text, [], [])
                )
                assistant_msg = Message(
                    user_id=user_id,
                    conversation_id=conversation_id,
                    role="assistant",
                    content=cleaned_text,
                    citations=used_citations,
                )
                db.add(assistant_msg)
                db.commit()
                db.refresh(assistant_msg)
                seq += 1
                yield _sse_event(
                    "done",
                    seq,
                    {
                        "message_id": assistant_msg.id,
                        "model": chunk.response.model,
                        "input_tokens": chunk.response.input_tokens,
                        "output_tokens": chunk.response.output_tokens,
                        "citations": used_citations,
                        "unknown_markers": unknown_markers,
                        "cleaned_content": cleaned_text,
                    },
                )
    except AppError as exc:
        seq += 1
        yield _sse_event("error", seq, {"code": exc.code, "message": exc.message})
    except Exception:
        seq += 1
        yield _sse_event(
            "error",
            seq,
            {"code": "STREAM_ERROR", "message": "Failed to stream assistant response."},
        )
