import asyncio
import heapq
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.entities import RateLimitState


def estimate_tokens(text: str) -> int:
    """Conservative token estimate (~3.5 chars per token + overhead)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


@dataclass(frozen=True)
class RateLimitWaitInfo:
    """Information about a rate-limit wait."""

    model: str
    reset_at: datetime
    reason: str


@dataclass(order=True)
class _QueuedWaiter:
    priority: int
    seq: int
    future: asyncio.Future[None]


class ModelRateLimiter:
    """Per-model RPM/RPD/TPM/TPD limiter with PostgreSQL persistence and priority queueing."""

    def __init__(
        self,
        settings: Settings,
        session_factory: Callable[[], Session] | None = None,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._lock = asyncio.Lock()
        self._seq = 0
        self._queues: dict[str, list[_QueuedWaiter]] = {}
        self._memory_state: dict[str, dict[str, int | datetime]] = {}

    def _get_or_init_state(self, model: str, now: datetime) -> dict[str, int | datetime]:
        if model in self._memory_state:
            state = self._memory_state[model]
        elif self._session_factory is not None:
            with self._session_factory() as db:
                row = db.get(RateLimitState, model)
                if row is None:
                    state = {
                        "minute_window_start": now,
                        "day_window_start": now.replace(hour=0, minute=0, second=0, microsecond=0),
                        "rpm_used": 0,
                        "tpm_used": 0,
                        "rpd_used": 0,
                        "tpd_used": 0,
                        "blocked_until": now,
                    }
                    db.add(
                        RateLimitState(
                            model=model,
                            minute_window_start=now,
                            day_window_start=now.replace(hour=0, minute=0, second=0, microsecond=0),
                            rpm_used=0,
                            tpm_used=0,
                            rpd_used=0,
                            tpd_used=0,
                            blocked_until=None,
                        )
                    )
                    db.commit()
                else:
                    state = {
                        "minute_window_start": row.minute_window_start,
                        "day_window_start": row.day_window_start,
                        "rpm_used": row.rpm_used,
                        "tpm_used": row.tpm_used,
                        "rpd_used": row.rpd_used,
                        "tpd_used": row.tpd_used,
                        "blocked_until": row.blocked_until or now,
                    }
                self._memory_state[model] = state
        else:
            state = {
                "minute_window_start": now,
                "day_window_start": now.replace(hour=0, minute=0, second=0, microsecond=0),
                "rpm_used": 0,
                "tpm_used": 0,
                "rpd_used": 0,
                "tpd_used": 0,
                "blocked_until": now,
            }
            self._memory_state[model] = state

        # Roll over minute window
        min_start = state["minute_window_start"]
        assert isinstance(min_start, datetime)
        if min_start.tzinfo is None:
            min_start = min_start.replace(tzinfo=UTC)
        if now - min_start >= timedelta(minutes=1):
            state["minute_window_start"] = now
            state["rpm_used"] = 0
            state["tpm_used"] = 0

        # Roll over day window
        day_start = state["day_window_start"]
        assert isinstance(day_start, datetime)
        if day_start.tzinfo is None:
            day_start = day_start.replace(tzinfo=UTC)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if today_start > day_start:
            state["day_window_start"] = today_start
            state["rpd_used"] = 0
            state["tpd_used"] = 0

        return state

    def _persist_state(self, model: str, state: dict[str, int | datetime]) -> None:
        if self._session_factory is None:
            return
        with self._session_factory() as db:
            row = db.get(RateLimitState, model)
            if row is None:
                row = RateLimitState(model=model)
                db.add(row)
            row.minute_window_start = state["minute_window_start"]  # type: ignore[assignment]
            row.day_window_start = state["day_window_start"]  # type: ignore[assignment]
            row.rpm_used = int(state["rpm_used"])  # type: ignore[arg-type]
            row.tpm_used = int(state["tpm_used"])  # type: ignore[arg-type]
            row.rpd_used = int(state["rpd_used"])  # type: ignore[arg-type]
            row.tpd_used = int(state["tpd_used"])  # type: ignore[arg-type]
            blocked = state["blocked_until"]
            row.blocked_until = blocked if isinstance(blocked, datetime) else None
            db.commit()

    def check_request_budget(self, estimated_total_tokens: int) -> None:
        """Ensure a single request does not exceed MAX_REQUEST_TOKENS."""
        if estimated_total_tokens > self._settings.max_request_tokens:
            raise AppError(
                code="REQUEST_TOKEN_LIMIT_EXCEEDED",
                message=(
                    f"Estimated request tokens ({estimated_total_tokens}) exceed "
                    f"MAX_REQUEST_TOKENS ({self._settings.max_request_tokens})."
                ),
                status_code=400,
            )

    async def acquire(
        self,
        model: str,
        estimated_tokens: int,
        priority: int = 1,
        on_wait: Callable[[RateLimitWaitInfo], None] | None = None,
    ) -> None:
        """Acquire capacity for a model call, queueing with priority if minute-limited."""
        self.check_request_budget(estimated_tokens)

        while True:
            wait_seconds = 0.0
            reset_at = datetime.now(UTC)

            async with self._lock:
                now = datetime.now(UTC)
                state = self._get_or_init_state(model, now)

                rpd_used = int(state["rpd_used"])  # type: ignore[arg-type]
                tpd_used = int(state["tpd_used"])  # type: ignore[arg-type]
                if rpd_used + 1 > self._settings.groq_rpd or (
                    tpd_used + estimated_tokens > self._settings.groq_tpd
                ):
                    tomorrow = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
                        days=1
                    )
                    raise AppError(
                        code="DAILY_RATE_LIMIT_REACHED",
                        message=(
                            f"Daily limit reached for {model}. "
                            f"Resets at {tomorrow.isoformat()}."
                        ),
                        status_code=429,
                        retryable=True,
                    )

                blocked_until = state["blocked_until"]
                assert isinstance(blocked_until, datetime)
                if blocked_until.tzinfo is None:
                    blocked_until = blocked_until.replace(tzinfo=UTC)

                rpm_used = int(state["rpm_used"])  # type: ignore[arg-type]
                tpm_used = int(state["tpm_used"])  # type: ignore[arg-type]
                min_start = state["minute_window_start"]
                assert isinstance(min_start, datetime)
                if min_start.tzinfo is None:
                    min_start = min_start.replace(tzinfo=UTC)

                if blocked_until > now:
                    reset_at = blocked_until
                    wait_seconds = max(0.1, (blocked_until - now).total_seconds())
                elif (
                    rpm_used + 1 > self._settings.groq_rpm
                    or tpm_used + estimated_tokens > self._settings.groq_tpm
                ):
                    reset_at = min_start + timedelta(minutes=1)
                    wait_seconds = max(0.1, (reset_at - now).total_seconds())
                else:
                    state["rpm_used"] = rpm_used + 1
                    state["tpm_used"] = tpm_used + estimated_tokens
                    state["rpd_used"] = rpd_used + 1
                    state["tpd_used"] = tpd_used + estimated_tokens
                    self._persist_state(model, state)
                    return

            if on_wait is not None:
                on_wait(
                    RateLimitWaitInfo(
                        model=model,
                        reset_at=reset_at,
                        reason="Waiting for rate limit",
                    )
                )

            loop = asyncio.get_running_loop()
            fut: asyncio.Future[None] = loop.create_future()
            async with self._lock:
                self._seq += 1
                heap = self._queues.setdefault(model, [])
                heapq.heappush(heap, _QueuedWaiter(priority=priority, seq=self._seq, future=fut))

            await asyncio.sleep(min(wait_seconds, 60.0))

            async with self._lock:
                heap = self._queues.get(model, [])
                if heap:
                    waiter = heapq.heappop(heap)
                    if not waiter.future.done():
                        waiter.future.set_result(None)

    async def record_actual_usage(
        self,
        model: str,
        estimated_tokens: int,
        actual_tokens: int,
        retry_after_seconds: float | None = None,
    ) -> None:
        """Adjust token counters with actual usage and optional retry-after header."""
        delta = actual_tokens - estimated_tokens
        async with self._lock:
            now = datetime.now(UTC)
            state = self._get_or_init_state(model, now)
            state["tpm_used"] = max(0, int(state["tpm_used"]) + delta)  # type: ignore[arg-type]
            state["tpd_used"] = max(0, int(state["tpd_used"]) + delta)  # type: ignore[arg-type]
            if retry_after_seconds is not None and retry_after_seconds > 0:
                state["blocked_until"] = now + timedelta(seconds=retry_after_seconds)
            self._persist_state(model, state)
            self._last_updated = time.monotonic()
