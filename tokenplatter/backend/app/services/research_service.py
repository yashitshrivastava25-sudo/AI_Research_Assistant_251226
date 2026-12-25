import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session

from app.agents.events import append_event
from app.agents.graph import build_research_graph, estimate_plan_tokens, generate_research_plan
from app.agents.state import ResearchState
from app.core.config import Settings
from app.core.errors import AppError
from app.llm.base import LLMProvider
from app.models.entities import AgentExecution, Event, ResearchTask, Source, ToolExecution
from app.rag.embeddings import EmbeddingProvider
from app.rag.vector_store import VectorStore
from app.schemas.research import (
    AgentActivityItem,
    AgentActivityResponse,
    ResearchEventResponse,
    ResearchPlan,
    ResearchTaskDetailResponse,
    ResearchTaskResponse,
    SourceResponse,
)
from app.services.chat_service import ensure_user_record

# Shared in-process checkpointer and active task registry (one active execution per task)
_CHECKPOINTER = MemorySaver()
_ACTIVE_TASKS: set[str] = set()
_BG_TASKS: dict[str, asyncio.Task[None]] = {}


def _to_task_response(task: ResearchTask) -> ResearchTaskResponse:
    plan_dict = task.plan if isinstance(task.plan, dict) else None
    est = estimate_plan_tokens(plan_dict) if plan_dict else 1200
    return ResearchTaskResponse(
        id=task.id,
        objective=task.objective,
        plan=plan_dict,
        status=task.status,
        tokens_used=task.tokens_used,
        estimated_tokens=est,
        error_message=task.error_message,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def get_owned_task(db: Session, user_id: str, task_id: str) -> ResearchTask:
    task = db.scalar(
        select(ResearchTask).where(ResearchTask.id == task_id, ResearchTask.user_id == user_id)
    )
    if task is None:
        raise AppError(code="NOT_FOUND", message="Research task not found.", status_code=404)
    return task


def list_research_tasks(db: Session, user_id: str) -> list[ResearchTaskResponse]:
    rows = db.scalars(
        select(ResearchTask)
        .where(ResearchTask.user_id == user_id)
        .order_by(desc(ResearchTask.created_at))
    ).all()
    return [_to_task_response(r) for r in rows]


def get_research_detail(db: Session, user_id: str, task_id: str) -> ResearchTaskDetailResponse:
    task = get_owned_task(db, user_id, task_id)
    sources = db.scalars(
        select(Source)
        .where(Source.task_id == task_id, Source.user_id == user_id)
        .order_by(asc(Source.retrieved_at))
    ).all()
    events = db.scalars(
        select(Event)
        .where(Event.task_id == task_id, Event.user_id == user_id)
        .order_by(asc(Event.sequence))
    ).all()
    return ResearchTaskDetailResponse(
        **_to_task_response(task).model_dump(),
        sources=[
            SourceResponse(
                id=s.id,
                kind=s.kind,
                chunk_id=s.chunk_id,
                url=s.url,
                title=s.title,
                excerpt=s.excerpt,
                score=s.score,
                retrieved_at=s.retrieved_at,
            )
            for s in sources
        ],
        events=[
            ResearchEventResponse(
                sequence=e.sequence,
                event_type=e.event_type,
                payload=e.payload,
                created_at=e.created_at,
            )
            for e in events
        ],
    )


def create_research_task(
    db: Session,
    settings: Settings,
    user_id: str,
    email: str,
    name: str | None,
    objective: str,
    use_documents: bool,
    use_web: bool,
) -> ResearchTaskResponse:
    ensure_user_record(db, user_id, email, name)
    today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    today_runs = db.scalar(
        select(func.count())
        .select_from(ResearchTask)
        .where(ResearchTask.user_id == user_id, ResearchTask.created_at >= today_start)
    ) or 0
    if today_runs >= settings.daily_run_limit:
        raise AppError(
            code="DAILY_RUN_LIMIT_REACHED",
            message=f"Daily research run limit ({settings.daily_run_limit}) reached.",
            status_code=429,
            retryable=True,
        )

    initial_plan: dict[str, Any] = {
        "goal": objective[:200],
        "subtasks": [],
        "needs_web": bool(use_web and settings.tavily_api_key),
        "needs_documents": use_documents,
        "clarifying_question": None,
        "_meta": {"use_documents": use_documents, "use_web": use_web},
    }
    task = ResearchTask(
        user_id=user_id,
        objective=objective,
        plan=initial_plan,
        status="draft",
        tokens_used=0,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return _to_task_response(task)


async def plan_research_task(
    db: Session,
    llm: LLMProvider,
    settings: Settings,
    user_id: str,
    task_id: str,
) -> ResearchTaskResponse:
    task = get_owned_task(db, user_id, task_id)
    meta = (task.plan or {}).get("_meta", {}) if isinstance(task.plan, dict) else {}
    use_documents = bool(meta.get("use_documents", True))
    use_web = bool(meta.get("use_web", False))

    task.status = "planning"
    db.commit()

    try:
        plan, tokens = await generate_research_plan(
            db=db,
            llm=llm,
            settings=settings,
            user_id=user_id,
            task_id=task_id,
            objective=task.objective,
            use_documents=use_documents,
            use_web=use_web,
        )
        plan_payload = plan.model_dump()
        plan_payload["_meta"] = {"use_documents": use_documents, "use_web": use_web}
        task.plan = plan_payload
        task.tokens_used += tokens
        task.status = "planned"
        task.error_message = None
        db.commit()
        db.refresh(task)
        return _to_task_response(task)
    except Exception as exc:
        task.status = "failed"
        task.error_message = exc.message if isinstance(exc, AppError) else str(exc)
        db.commit()
        raise


def update_research_plan(
    db: Session,
    user_id: str,
    task_id: str,
    plan: ResearchPlan,
) -> ResearchTaskResponse:
    task = get_owned_task(db, user_id, task_id)
    meta = (task.plan or {}).get("_meta", {}) if isinstance(task.plan, dict) else {}
    plan_payload = plan.model_dump()
    plan_payload["_meta"] = meta
    task.plan = plan_payload
    if task.status == "draft":
        task.status = "planned"
    db.commit()
    db.refresh(task)
    return _to_task_response(task)


async def execute_research_task(
    db: Session,
    settings: Settings,
    llm: LLMProvider,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    user_id: str,
    task_id: str,
    approval_granted: bool = False,
) -> ResearchTaskResponse:
    """Run the LangGraph research workflow with single-execution guard."""
    if task_id in _ACTIVE_TASKS:
        raise AppError(
            code="TASK_ALREADY_RUNNING",
            message="This research task already has an active execution.",
            status_code=409,
        )

    task = get_owned_task(db, user_id, task_id)
    if not task.plan:
        raise AppError(
            code="PLAN_REQUIRED",
            message="Generate or provide a plan before running this research task.",
            status_code=400,
        )

    meta = task.plan.get("_meta", {}) if isinstance(task.plan, dict) else {}
    use_documents = bool(meta.get("use_documents", task.plan.get("needs_documents", True)))
    use_web = bool(meta.get("use_web", task.plan.get("needs_web", False)))

    _ACTIVE_TASKS.add(task_id)
    task.status = "running"
    task.error_message = None
    db.commit()

    try:
        graph = build_research_graph(
            db=db,
            settings=settings,
            llm=llm,
            embedder=embedder,
            vector_store=vector_store,
            checkpointer=_CHECKPOINTER,
        )
        initial_state: ResearchState = {
            "task_id": task_id,
            "user_id": user_id,
            "objective": task.objective,
            "use_documents": use_documents,
            "use_web": use_web,
            "plan": task.plan,
            "document_evidence": [],
            "web_evidence": [],
            "findings": {},
            "errors": [],
            "budget": {
                "max_tokens": settings.max_run_tokens,
                "tokens_used": task.tokens_used,
                "max_model_calls": settings.max_run_model_calls,
                "model_calls_used": 0,
            },
            "status": "running",
            "approval_required": False,
            "approval_reason": None,
            "approval_granted": approval_granted,
        }
        config = {"configurable": {"thread_id": task_id}}
        final_state = await graph.ainvoke(initial_state, config=config)

        new_status = str(final_state.get("status") or "completed")
        budget = final_state.get("budget") or {}
        errors = final_state.get("errors") or []
        findings = final_state.get("findings") or {}

        task.status = new_status
        task.tokens_used = int(budget.get("tokens_used", task.tokens_used))
        if findings:
            updated_plan = dict(task.plan)
            updated_plan["_findings"] = findings
            task.plan = updated_plan
        if errors:
            task.error_message = "; ".join(str(e) for e in errors)[:1000]
        db.commit()
        db.refresh(task)
        return _to_task_response(task)
    except Exception as exc:
        err_msg = exc.message if isinstance(exc, AppError) else str(exc)
        task.status = "failed"
        task.error_message = err_msg[:1000]
        db.commit()
        append_event(db, user_id, task_id, "error", {"message": err_msg})
        db.refresh(task)
        return _to_task_response(task)
    finally:
        _ACTIVE_TASKS.discard(task_id)


def pause_task(db: Session, user_id: str, task_id: str) -> ResearchTaskResponse:
    task = get_owned_task(db, user_id, task_id)
    task.status = "paused" if task_id not in _ACTIVE_TASKS else "pause_requested"
    db.commit()
    db.refresh(task)
    append_event(db, user_id, task_id, "node_finished", {"status": task.status, "control": "pause"})
    return _to_task_response(task)


def cancel_task(db: Session, user_id: str, task_id: str) -> ResearchTaskResponse:
    task = get_owned_task(db, user_id, task_id)
    task.status = "cancelled" if task_id not in _ACTIVE_TASKS else "cancel_requested"
    db.commit()
    db.refresh(task)
    append_event(db, user_id, task_id, "done", {"status": task.status, "control": "cancel"})
    return _to_task_response(task)


async def stream_task_events(
    db: Session,
    user_id: str,
    task_id: str,
    after_sequence: int = 0,
) -> AsyncIterator[str]:
    """Yield stored events for replay and short-poll while the task is active."""
    get_owned_task(db, user_id, task_id)
    last_seq = after_sequence

    for _ in range(120):
        db.expire_all()
        rows = db.scalars(
            select(Event)
            .where(
                Event.task_id == task_id,
                Event.user_id == user_id,
                Event.sequence > last_seq,
            )
            .order_by(asc(Event.sequence))
        ).all()
        for ev in rows:
            last_seq = ev.sequence
            payload = {
                "type": ev.event_type,
                "sequence": ev.sequence,
                "created_at": ev.created_at.isoformat(),
                **ev.payload,
            }
            yield f"event: {ev.event_type}\ndata: {json.dumps(payload)}\n\n"
            if ev.event_type == "done":
                return

        task = db.get(ResearchTask, task_id)
        if task is None or task.status in (
            "completed",
            "completed_with_gaps",
            "failed",
            "cancelled",
            "paused",
            "waiting_approval",
        ):
            return
        await asyncio.sleep(0.5)


def get_agent_activity(db: Session, settings: Settings, user_id: str) -> AgentActivityResponse:
    """Return real per-agent status, model, current task, errors, and logs."""
    specs = [
        ("planner", "Research Planner", settings.groq_fast_model),
        ("orchestrator", "Workflow Orchestrator", None),
        ("knowledge", "Knowledge Base Agent", None),
        ("research", "Web Research Agent", settings.groq_fast_model),
        ("analysis", "Analysis Agent", settings.groq_model),
        ("verification", "Verification Agent", settings.groq_model),
        ("report", "Report Writer Agent", settings.groq_model),
    ]

    agents: list[AgentActivityItem] = []
    for name, role, default_model in specs:
        latest_exec = db.scalar(
            select(AgentExecution)
            .where(AgentExecution.user_id == user_id, AgentExecution.agent_name == name)
            .order_by(desc(AgentExecution.created_at))
            .limit(1)
        )
        task_obj = (
            db.get(ResearchTask, latest_exec.task_id)
            if latest_exec is not None
            else None
        )
        latest_tool = db.scalar(
            select(ToolExecution)
            .where(ToolExecution.user_id == user_id)
            .order_by(desc(ToolExecution.created_at))
            .limit(1)
        )
        raw_status = latest_exec.status if latest_exec else "idle"
        display_status_map = {
            "idle": "Idle",
            "running": "Running",
            "planning": "Planning",
            "waiting_rate_limit": "Waiting for rate limit",
            "waiting_approval": "Waiting for approval",
            "completed": "Completed",
            "failed": "Failed",
        }
        status_label = display_status_map.get(raw_status, raw_status.title())

        logs: list[str] = []
        if latest_exec is not None:
            logs.append(f"Execution {latest_exec.id[:8]}: {status_label}")
            if latest_exec.error_message:
                logs.append(f"Error: {latest_exec.error_message}")

        agents.append(
            AgentActivityItem(
                agent_name=name,
                role=role,
                model=(latest_exec.model if latest_exec and latest_exec.model else default_model),
                status=status_label,
                current_task_id=latest_exec.task_id if latest_exec else None,
                current_task_objective=task_obj.objective[:120] if task_obj else None,
                last_tool=latest_tool.tool_name if latest_tool else None,
                last_error=latest_exec.error_message if latest_exec else None,
                started_at=latest_exec.created_at if latest_exec else None,
                updated_at=latest_exec.updated_at if latest_exec else None,
                recent_logs=logs,
            )
        )

    return AgentActivityResponse(
        agents=agents,
        pipeline_edges=[
            ("planner", "orchestrator"),
            ("orchestrator", "knowledge"),
            ("orchestrator", "research"),
            ("knowledge", "analysis"),
            ("research", "analysis"),
            ("analysis", "verification"),
            ("verification", "report"),
        ],
    )
