from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Literal, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

ReasoningEffort = Literal["low", "medium", "high"]
Priority = Literal["chat", "background"]


@dataclass(frozen=True)
class ChatMessageInput:
    """Single message passed to the LLM provider."""

    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class LLMRequest:
    """Normalized request payload for any LLMProvider."""

    user_id: str
    messages: list[ChatMessageInput]
    model: str
    max_completion_tokens: int = 1024
    temperature: float = 0.2
    reasoning_effort: ReasoningEffort | None = None
    priority: Priority = "chat"
    task_id: str | None = None


@dataclass(frozen=True)
class LLMResponse:
    """Normalized completion response and usage metrics."""

    content: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    finish_reason: str | None


@dataclass(frozen=True)
class LLMStreamChunk:
    """Single chunk emitted during plain-text streaming."""

    delta: str = ""
    done: bool = False
    response: LLMResponse | None = None
    rate_limit_reset_at: str | None = None


class LLMProvider(Protocol):
    """Provider-agnostic LLM interface. Only app.llm may import Groq."""

    async def verify_models(self) -> dict[str, bool]:
        """Verify configured model IDs against the provider's models endpoint."""
        ...

    async def generate_text(self, request: LLMRequest) -> LLMResponse:
        """Generate a non-streaming plain-text completion."""
        ...

    def stream_text(self, request: LLMRequest) -> AsyncIterator[LLMStreamChunk]:
        """Stream a plain-text completion."""
        ...

    async def generate_structured(
        self,
        request: LLMRequest,
        schema_model: type[T],
        schema_name: str,
        json_schema: dict[str, Any],
    ) -> tuple[T, LLMResponse]:
        """Generate a strict JSON-schema structured output validated by Pydantic."""
        ...
