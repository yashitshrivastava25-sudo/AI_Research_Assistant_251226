import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.entities import ToolExecution

InputT = TypeVar("InputT", bound=BaseModel)
OutputT = TypeVar("OutputT", bound=BaseModel)


@dataclass(frozen=True)
class ToolContext:
    """Server-side execution context injected into every tool call."""

    user_id: str
    agent_name: str
    task_id: str | None
    db: Session


@dataclass(frozen=True)
class ToolSpec(Generic[InputT, OutputT]):
    """Registered tool metadata, schema, permissions, and execution handler."""

    name: str
    description: str
    input_model: type[InputT]
    output_model: type[OutputT]
    permitted_agents: frozenset[str]
    timeout_seconds: float
    max_retries: int
    availability_check: Callable[[], tuple[bool, str | None]]
    handler: Callable[[InputT, ToolContext], Awaitable[OutputT]]


async def execute_tool(
    spec: ToolSpec[InputT, OutputT],
    raw_input: InputT | dict[str, object],
    ctx: ToolContext,
) -> OutputT:
    """Validate permissions, availability, input schema, timeout, retry, and log execution."""
    if ctx.agent_name not in spec.permitted_agents:
        raise AppError(
            code="TOOL_FORBIDDEN",
            message=f"Agent '{ctx.agent_name}' is not permitted to use tool '{spec.name}'.",
            status_code=403,
        )

    available, reason = spec.availability_check()
    if not available:
        _record_tool_execution(
            ctx=ctx,
            tool_name=spec.name,
            status="unavailable",
            latency_ms=0,
            error_message=reason or "Tool is unavailable.",
        )
        raise AppError(
            code="TOOL_UNAVAILABLE",
            message=reason or f"Tool '{spec.name}' is unavailable.",
            status_code=503,
        )

    validated_input = (
        raw_input
        if isinstance(raw_input, spec.input_model)
        else spec.input_model.model_validate(raw_input)
    )

    last_exc: Exception | None = None
    attempts = max(1, spec.max_retries + 1)
    start = time.perf_counter()

    for attempt in range(attempts):
        try:
            result = await asyncio.wait_for(
                spec.handler(validated_input, ctx),
                timeout=spec.timeout_seconds,
            )
            validated_output = (
                result
                if isinstance(result, spec.output_model)
                else spec.output_model.model_validate(result)
            )
            latency_ms = int((time.perf_counter() - start) * 1000)
            _record_tool_execution(
                ctx=ctx,
                tool_name=spec.name,
                status="completed",
                latency_ms=latency_ms,
                error_message=None,
            )
            return validated_output
        except AppError as exc:
            # Never retry non-retryable application errors (e.g., invalid key / 4xx)
            if not exc.retryable:
                latency_ms = int((time.perf_counter() - start) * 1000)
                _record_tool_execution(
                    ctx=ctx,
                    tool_name=spec.name,
                    status="failed",
                    latency_ms=latency_ms,
                    error_message=exc.message,
                )
                raise
            last_exc = exc
        except Exception as exc:
            last_exc = exc

        if attempt < attempts - 1:
            await asyncio.sleep(0.5 * (2**attempt))

    latency_ms = int((time.perf_counter() - start) * 1000)
    err_msg = str(last_exc) if last_exc is not None else "Tool execution failed."
    _record_tool_execution(
        ctx=ctx,
        tool_name=spec.name,
        status="failed",
        latency_ms=latency_ms,
        error_message=err_msg[:500],
    )
    raise AppError(
        code="TOOL_EXECUTION_FAILED",
        message=f"Tool '{spec.name}' failed: {err_msg}",
        status_code=502,
        retryable=True,
    ) from last_exc


def _record_tool_execution(
    ctx: ToolContext,
    tool_name: str,
    status: str,
    latency_ms: int,
    error_message: str | None,
) -> None:
    ctx.db.add(
        ToolExecution(
            user_id=ctx.user_id,
            task_id=ctx.task_id,
            tool_name=tool_name,
            status=status,
            latency_ms=latency_ms,
            error_message=error_message,
        )
    )
    ctx.db.commit()
