from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import AgentExecution, Event


def append_event(
    db: Session,
    user_id: str,
    task_id: str,
    event_type: str,
    payload: dict[str, Any],
) -> Event:
    """Append a sequenced event row for a research task."""
    current_max = db.scalar(
        select(func.max(Event.sequence)).where(
            Event.task_id == task_id,
            Event.user_id == user_id,
        )
    )
    next_seq = int(current_max or 0) + 1
    ev = Event(
        user_id=user_id,
        task_id=task_id,
        sequence=next_seq,
        event_type=event_type,
        payload=payload,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return ev


def start_agent_execution(
    db: Session,
    user_id: str,
    task_id: str,
    agent_name: str,
    model: str | None,
    status: str = "running",
) -> AgentExecution:
    row = AgentExecution(
        user_id=user_id,
        task_id=task_id,
        agent_name=agent_name,
        model=model,
        status=status,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def finish_agent_execution(
    db: Session,
    row: AgentExecution,
    status: str,
    error_message: str | None = None,
) -> None:
    row.status = status
    row.error_message = error_message[:500] if error_message else None
    db.commit()
