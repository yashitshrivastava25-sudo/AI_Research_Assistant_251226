import json
from collections.abc import AsyncIterator

from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.llm.base import ChatMessageInput, LLMProvider, LLMRequest
from app.llm.rate_limiter import estimate_tokens
from app.models.entities import Conversation, Message, User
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
) -> AsyncIterator[str]:
    """Persist user message, stream assistant reply via SSE, and save assistant message."""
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

    budget = max(1000, settings.max_request_tokens - 1500)
    prompt_messages = _build_prompt_messages(history, conv.summary, budget)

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
                assistant_msg = Message(
                    user_id=user_id,
                    conversation_id=conversation_id,
                    role="assistant",
                    content=chunk.response.content or "".join(full_reply),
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
