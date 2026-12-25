from collections.abc import AsyncIterator, Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.database import Base, get_db
from app.llm.base import LLMRequest, LLMResponse, LLMStreamChunk, T
from app.llm.factory import get_llm_provider
from app.llm.rate_limiter import ModelRateLimiter
from app.main import create_app


class FakeLLMProvider:
    async def verify_models(self) -> dict[str, bool]:
        return {"openai/gpt-oss-120b": True, "openai/gpt-oss-20b": True}

    async def generate_text(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse(
            content="Fake reply",
            model=request.model,
            input_tokens=10,
            output_tokens=5,
            latency_ms=12,
            finish_reason="stop",
        )

    async def stream_text(self, request: LLMRequest) -> AsyncIterator[LLMStreamChunk]:
        yield LLMStreamChunk(delta="Hello ")
        yield LLMStreamChunk(delta="world!")
        yield LLMStreamChunk(
            done=True,
            response=LLMResponse(
                content="Hello world!",
                model=request.model,
                input_tokens=20,
                output_tokens=6,
                latency_ms=25,
                finish_reason="stop",
            ),
        )

    async def generate_structured(
        self,
        request: LLMRequest,
        schema_model: type[T],
        schema_name: str,
        json_schema: dict[str, Any],
    ) -> tuple[T, LLMResponse]:
        raise NotImplementedError


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_settings() -> Settings:
        return Settings(allowed_emails="user@example.com,other@example.com")

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    app.dependency_overrides[get_llm_provider] = lambda: FakeLLMProvider()

    with TestClient(app) as test_client:
        yield test_client


def _auth_as(monkeypatch: pytest.MonkeyPatch, uid: str, email: str) -> dict[str, str]:
    def fake_verify(token: str, settings: Settings) -> dict[str, Any]:
        return {"uid": uid, "email": email, "name": "Tester"}

    monkeypatch.setattr("app.core.security.verify_firebase_token", fake_verify)
    return {"Authorization": f"Bearer {uid}"}


async def test_rate_limiter_enforces_max_request_tokens() -> None:
    limiter = ModelRateLimiter(Settings(max_request_tokens=100))
    with pytest.raises(Exception) as exc_info:
        await limiter.acquire("openai/gpt-oss-120b", estimated_tokens=150)
    assert "REQUEST_TOKEN_LIMIT_EXCEEDED" in str(exc_info.value.code)  # type: ignore[attr-defined]


async def test_rate_limiter_enforces_daily_limit() -> None:
    limiter = ModelRateLimiter(Settings(groq_rpd=1, groq_rpm=30, groq_tpm=8000, groq_tpd=200000))
    await limiter.acquire("openai/gpt-oss-20b", estimated_tokens=100)
    with pytest.raises(Exception) as exc_info:
        await limiter.acquire("openai/gpt-oss-20b", estimated_tokens=100)
    assert "DAILY_RATE_LIMIT_REACHED" in str(exc_info.value.code)  # type: ignore[attr-defined]


def test_conversation_crud_and_ownership(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers_u1 = _auth_as(monkeypatch, "u1", "user@example.com")
    create_resp = client.post(
        "/api/conversations",
        json={"title": "My Research", "mode": "knowledge"},
        headers=headers_u1,
    )
    assert create_resp.status_code == 201
    conv_id = create_resp.json()["id"]

    list_resp = client.get("/api/conversations", headers=headers_u1)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    patch_resp = client.patch(
        f"/api/conversations/{conv_id}",
        json={"title": "Renamed Chat"},
        headers=headers_u1,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["title"] == "Renamed Chat"

    # Another user cannot access u1's conversation
    headers_u2 = _auth_as(monkeypatch, "u2", "other@example.com")
    other_resp = client.get(f"/api/conversations/{conv_id}/messages", headers=headers_u2)
    assert other_resp.status_code == 404

    headers_u1 = _auth_as(monkeypatch, "u1", "user@example.com")
    del_resp = client.delete(f"/api/conversations/{conv_id}", headers=headers_u1)
    assert del_resp.status_code == 204


def test_streaming_chat_and_usage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = _auth_as(monkeypatch, "u1", "user@example.com")
    stream_conv_id = client.post(
        "/api/conversations",
        json={"title": "Stream Test", "mode": "research"},
        headers=headers,
    ).json()["id"]

    stream_resp = client.post(
        f"/api/conversations/{stream_conv_id}/messages",
        json={"content": "Hi there"},
        headers=headers,
    )
    assert stream_resp.status_code == 200
    assert "event: token" in stream_resp.text
    assert "Hello " in stream_resp.text
    assert "event: done" in stream_resp.text

    msgs_resp = client.get(f"/api/conversations/{stream_conv_id}/messages", headers=headers)
    assert msgs_resp.status_code == 200
    msgs = msgs_resp.json()
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[1]["role"] == "assistant"
    assert msgs[1]["content"] == "Hello world!"

    cap_resp = client.get("/api/capabilities", headers=headers)
    assert cap_resp.status_code == 200
    assert cap_resp.json()["primary_model"] == "openai/gpt-oss-120b"

    usage_resp = client.get("/api/usage", headers=headers)
    assert usage_resp.status_code == 200
