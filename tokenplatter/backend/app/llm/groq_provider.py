import json
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

from groq import AsyncGroq, RateLimitError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.llm.base import (
    ChatMessageInput,
    LLMRequest,
    LLMResponse,
    LLMStreamChunk,
    T,
)
from app.llm.rate_limiter import ModelRateLimiter, RateLimitWaitInfo, estimate_tokens
from app.models.entities import LLMCall


class GroqProvider:
    """Groq LLMProvider implementation. Only this module imports the groq SDK."""

    def __init__(
        self,
        settings: Settings,
        rate_limiter: ModelRateLimiter,
        session_factory: Callable[[], Session] | None = None,
    ) -> None:
        self._settings = settings
        self._rate_limiter = rate_limiter
        self._session_factory = session_factory
        self._client: AsyncGroq | None = (
            AsyncGroq(api_key=settings.groq_api_key) if settings.groq_api_key else None
        )

    @property
    def is_configured(self) -> bool:
        return bool(self._settings.groq_api_key)

    def _require_client(self) -> AsyncGroq:
        if self._client is None:
            raise AppError(
                code="LLM_UNAVAILABLE",
                message="Groq API key is not configured. Set GROQ_API_KEY in .env.",
                status_code=503,
            )
        return self._client

    def _estimate_request_tokens(self, request: LLMRequest) -> int:
        prompt_tokens = sum(estimate_tokens(m.content) + 4 for m in request.messages)
        return prompt_tokens + request.max_completion_tokens

    def _log_call(
        self,
        request: LLMRequest,
        input_tokens: int,
        output_tokens: int,
        latency_ms: int,
        finish_reason: str | None,
        status: str,
    ) -> None:
        if self._session_factory is None:
            return
        with self._session_factory() as db:
            db.add(
                LLMCall(
                    user_id=request.user_id,
                    task_id=request.task_id,
                    model=request.model,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    latency_ms=latency_ms,
                    finish_reason=finish_reason,
                    status=status,
                )
            )
            db.commit()

    async def verify_models(self) -> dict[str, bool]:
        """Verify configured model IDs against Groq's models endpoint."""
        targets = [self._settings.groq_model, self._settings.groq_fast_model]
        if not self.is_configured:
            return {m: False for m in targets}
        client = self._require_client()
        try:
            models_page = await client.models.list()
            available = {m.id for m in models_page.data}
            return {m: (m in available) for m in targets}
        except Exception:
            return {m: False for m in targets}

    def _build_kwargs(
        self,
        request: LLMRequest,
        messages: list[dict[str, str]],
        stream: bool = False,
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": messages,
            "max_completion_tokens": request.max_completion_tokens,
            "temperature": request.temperature,
            "stream": stream,
        }
        if request.reasoning_effort is not None:
            kwargs["extra_body"] = {"reasoning_effort": request.reasoning_effort}
        if response_format is not None:
            kwargs["response_format"] = response_format
        return kwargs

    async def generate_text(self, request: LLMRequest) -> LLMResponse:
        """Generate a non-streaming plain-text completion."""
        client = self._require_client()
        est_tokens = self._estimate_request_tokens(request)
        priority = 0 if request.priority == "chat" else 1
        await self._rate_limiter.acquire(request.model, est_tokens, priority=priority)

        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        start = time.perf_counter()
        try:
            completion = await client.chat.completions.create(
                **self._build_kwargs(request, messages, stream=False)
            )
        except RateLimitError as exc:
            latency_ms = int((time.perf_counter() - start) * 1000)
            self._log_call(request, 0, 0, latency_ms, "rate_limit", "failed")
            raise AppError(
                code="GROQ_RATE_LIMIT",
                message="Groq rate limit reached. Please retry shortly.",
                status_code=429,
                retryable=True,
            ) from exc
        except Exception as exc:
            latency_ms = int((time.perf_counter() - start) * 1000)
            self._log_call(request, 0, 0, latency_ms, "error", "failed")
            raise AppError(
                code="LLM_CALL_FAILED",
                message="Failed to generate completion from Groq.",
                status_code=502,
                retryable=True,
            ) from exc

        latency_ms = int((time.perf_counter() - start) * 1000)
        choice = completion.choices[0]
        content = choice.message.content or ""
        usage = completion.usage
        in_tok = int(usage.prompt_tokens) if usage else 0
        out_tok = int(usage.completion_tokens) if usage else 0
        finish_reason = choice.finish_reason

        await self._rate_limiter.record_actual_usage(request.model, est_tokens, in_tok + out_tok)
        self._log_call(request, in_tok, out_tok, latency_ms, finish_reason, "success")

        return LLMResponse(
            content=content,
            model=request.model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            latency_ms=latency_ms,
            finish_reason=finish_reason,
        )

    async def stream_text(self, request: LLMRequest) -> AsyncIterator[LLMStreamChunk]:
        """Stream plain-text completion chunks."""
        client = self._require_client()
        est_tokens = self._estimate_request_tokens(request)
        priority = 0 if request.priority == "chat" else 1
        wait_events: list[RateLimitWaitInfo] = []

        await self._rate_limiter.acquire(
            request.model,
            est_tokens,
            priority=priority,
            on_wait=wait_events.append,
        )
        for info in wait_events:
            yield LLMStreamChunk(rate_limit_reset_at=info.reset_at.isoformat())

        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        start = time.perf_counter()
        chunks_text: list[str] = []
        in_tok = 0
        out_tok = 0
        finish_reason: str | None = None

        try:
            stream = await client.chat.completions.create(
                **self._build_kwargs(request, messages, stream=True)
            )
            async for event in stream:
                if event.choices:
                    delta = event.choices[0].delta.content or ""
                    if delta:
                        chunks_text.append(delta)
                        yield LLMStreamChunk(delta=delta)
                    if event.choices[0].finish_reason:
                        finish_reason = event.choices[0].finish_reason
                usage = getattr(event, "usage", None)
                if usage is None and getattr(event, "x_groq", None):
                    usage = getattr(event.x_groq, "usage", None)
                if usage is not None:
                    in_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
                    out_tok = int(getattr(usage, "completion_tokens", 0) or 0)
        except Exception as exc:
            latency_ms = int((time.perf_counter() - start) * 1000)
            self._log_call(request, in_tok, out_tok, latency_ms, "error", "failed")
            raise AppError(
                code="LLM_STREAM_FAILED",
                message="Streaming response from Groq failed.",
                status_code=502,
                retryable=True,
            ) from exc

        latency_ms = int((time.perf_counter() - start) * 1000)
        full_content = "".join(chunks_text)
        if out_tok == 0 and full_content:
            out_tok = estimate_tokens(full_content)
        if in_tok == 0:
            in_tok = sum(estimate_tokens(m.content) + 4 for m in request.messages)

        await self._rate_limiter.record_actual_usage(request.model, est_tokens, in_tok + out_tok)
        self._log_call(request, in_tok, out_tok, latency_ms, finish_reason, "success")

        yield LLMStreamChunk(
            done=True,
            response=LLMResponse(
                content=full_content,
                model=request.model,
                input_tokens=in_tok,
                output_tokens=out_tok,
                latency_ms=latency_ms,
                finish_reason=finish_reason,
            ),
        )

    async def generate_structured(
        self,
        request: LLMRequest,
        schema_model: type[T],
        schema_name: str,
        json_schema: dict[str, Any],
    ) -> tuple[T, LLMResponse]:
        """Generate strict JSON-schema structured output with Pydantic validation + 1 repair."""
        client = self._require_client()
        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": schema_name,
                "strict": True,
                "schema": json_schema,
            },
        }

        current_messages = list(request.messages)
        last_error = ""
        for attempt in range(2):
            attempt_req = LLMRequest(
                user_id=request.user_id,
                messages=current_messages,
                model=request.model,
                max_completion_tokens=request.max_completion_tokens,
                temperature=request.temperature,
                reasoning_effort=request.reasoning_effort,
                priority=request.priority,
                task_id=request.task_id,
            )
            est_tokens = self._estimate_request_tokens(attempt_req)
            priority = 0 if attempt_req.priority == "chat" else 1
            await self._rate_limiter.acquire(attempt_req.model, est_tokens, priority=priority)

            messages_dict = [{"role": m.role, "content": m.content} for m in current_messages]
            start = time.perf_counter()
            completion = await client.chat.completions.create(
                **self._build_kwargs(
                    attempt_req,
                    messages_dict,
                    stream=False,
                    response_format=response_format,
                )
            )
            latency_ms = int((time.perf_counter() - start) * 1000)
            choice = completion.choices[0]
            raw_content = choice.message.content or ""
            usage = completion.usage
            in_tok = int(usage.prompt_tokens) if usage else 0
            out_tok = int(usage.completion_tokens) if usage else 0
            finish_reason = choice.finish_reason

            await self._rate_limiter.record_actual_usage(
                attempt_req.model, est_tokens, in_tok + out_tok
            )
            try:
                parsed_json = json.loads(raw_content)
                validated = schema_model.model_validate(parsed_json)
                self._log_call(attempt_req, in_tok, out_tok, latency_ms, finish_reason, "success")
                return validated, LLMResponse(
                    content=raw_content,
                    model=attempt_req.model,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    latency_ms=latency_ms,
                    finish_reason=finish_reason,
                )
            except (json.JSONDecodeError, ValidationError) as exc:
                self._log_call(attempt_req, in_tok, out_tok, latency_ms, finish_reason, "failed")
                last_error = str(exc)
                if attempt == 0:
                    current_messages.append(
                        ChatMessageInput(role="assistant", content=raw_content)
                    )
                    current_messages.append(
                        ChatMessageInput(
                            role="user",
                            content=(
                                f"Your previous JSON failed validation: {last_error}. "
                                "Return valid JSON matching the schema."
                            ),
                        )
                    )

        raise AppError(
            code="STRUCTURED_OUTPUT_INVALID",
            message=f"Structured output failed validation after repair: {last_error}",
            status_code=502,
            retryable=True,
        )
