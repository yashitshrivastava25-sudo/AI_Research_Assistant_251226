from collections.abc import AsyncIterator, Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.database import Base, get_db
from app.core.errors import AppError
from app.llm.base import LLMRequest, LLMResponse, LLMStreamChunk, T
from app.llm.factory import get_llm_provider
from app.main import create_app
from app.rag.vector_store import VectorCandidate
from app.services import rag_service
from app.tools.base import ToolContext, execute_tool
from app.tools.registry import WebSearchInput, build_web_search_tool


class FakeEmbedder:
    def count_tokens(self, text: str) -> int:
        return max(1, len(text) // 4)

    async def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [[0.9, 0.1, 0.0] for _ in texts]

    async def embed_query(self, text: str) -> list[float]:
        return [0.9, 0.1, 0.0]

    async def rerank(self, query: str, documents: list[str]) -> list[float]:
        return [0.95 - i * 0.05 for i in range(len(documents))]


class FakeVectorStore:
    def __init__(self) -> None:
        self.items: dict[str, tuple[list[float], str, dict[str, Any]]] = {}

    def upsert_chunks(
        self,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        for cid, emb, doc, meta in zip(ids, embeddings, documents, metadatas, strict=False):
            self.items[cid] = (emb, doc, meta)

    def query_candidates(
        self,
        user_id: str,
        query_embedding: list[float],
        n_results: int = 20,
        document_id: str | None = None,
    ) -> list[VectorCandidate]:
        return [
            VectorCandidate(chunk_id=cid, text=doc, metadata=meta, cosine_similarity=0.91)
            for cid, (_emb, doc, meta) in self.items.items()
            if meta.get("user_id") == user_id
        ][:n_results]

    def delete_document_vectors(
        self, user_id: str, document_id: str, index_version: int | None = None
    ) -> None:
        return None


class FakeResearchLLM:
    async def verify_models(self) -> dict[str, bool]:
        return {"openai/gpt-oss-120b": True, "openai/gpt-oss-20b": True}

    async def generate_text(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse("Short summary note.", request.model, 10, 6, 8, "stop")

    async def stream_text(self, request: LLMRequest) -> AsyncIterator[LLMStreamChunk]:
        yield LLMStreamChunk(done=True, response=LLMResponse("", request.model, 0, 0, 0, "stop"))

    async def generate_structured(
        self,
        request: LLMRequest,
        schema_model: type[T],
        schema_name: str,
        json_schema: dict[str, Any],
    ) -> tuple[T, LLMResponse]:
        if schema_name == "research_plan":
            payload: dict[str, Any] = {
                "goal": "Compare RAG and fine-tuning",
                "subtasks": [
                    {
                        "id": "s1",
                        "title": "Search internal docs",
                        "agent": "knowledge",
                        "depends_on": [],
                        "queries": ["RAG benefits"],
                    },
                    {
                        "id": "s2",
                        "title": "Search web benchmarks",
                        "agent": "research",
                        "depends_on": [],
                        "queries": ["RAG vs fine-tuning"],
                    },
                ],
                "needs_web": True,
                "needs_documents": True,
                "clarifying_question": None,
            }
            return schema_model.model_validate(payload), LLMResponse(
                "{}", request.model, 40, 30, 12, "stop"
            )
        if schema_name == "research_analysis":
            analysis_payload: dict[str, Any] = {
                "summary": "RAG grounds answers in current documents.",
                "claims": [{"claim": "RAG reduces hallucinations.", "evidence_ids": ["src-1"]}],
                "comparisons": ["RAG updates cheaply; fine-tuning changes weights."],
                "pros": ["Up-to-date context"],
                "cons": ["Retrieval latency"],
                "gaps": [],
            }
            return schema_model.model_validate(analysis_payload), LLMResponse(
                "{}", request.model, 60, 40, 20, "stop"
            )
        if schema_name == "research_verification":
            ver_payload: dict[str, Any] = {
                "results": [
                    {
                        "claim": "RAG reduces hallucinations.",
                        "status": "supported",
                        "reason": "Grounded in rag.md.",
                        "evidence_ids": ["src-1"],
                    }
                ]
            }
            return schema_model.model_validate(ver_payload), LLMResponse(
                "{}", request.model, 30, 20, 10, "stop"
            )
        raise AssertionError(f"Unexpected schema_name: {schema_name}")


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
    db_session: Session, tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    app = create_app()
    fake_store = FakeVectorStore()
    fake_embedder = FakeEmbedder()

    def _override_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_settings() -> Settings:
        return Settings(
            allowed_emails="user@example.com,other@example.com",
            upload_dir=str(tmp_path / "uploads"),
            tavily_api_key="test-tavily-key",
            daily_run_limit=4,
        )

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    app.dependency_overrides[get_llm_provider] = lambda: FakeResearchLLM()
    app.dependency_overrides[rag_service.get_embedding_provider] = lambda: fake_embedder
    app.dependency_overrides[rag_service.get_vector_store] = lambda: fake_store

    def fake_verify(token: str, settings: Settings) -> dict[str, Any]:
        if token == "u2":
            return {"uid": "u2", "email": "other@example.com", "name": "Other"}
        return {"uid": "u1", "email": "user@example.com", "name": "Tester"}

    monkeypatch.setattr("app.core.security.verify_firebase_token", fake_verify)
    with TestClient(app) as test_client:
        yield test_client


async def test_web_search_tool_unavailable_and_permissions(db_session: Session) -> None:
    tool = build_web_search_tool(Settings(tavily_api_key=""))
    ctx_bad_agent = ToolContext(user_id="u1", agent_name="planner", task_id=None, db=db_session)
    with pytest.raises(AppError) as exc1:
        await execute_tool(tool, WebSearchInput(query="test"), ctx_bad_agent)
    assert exc1.value.code == "TOOL_FORBIDDEN"

    ctx_ok_agent = ToolContext(user_id="u1", agent_name="research", task_id=None, db=db_session)
    with pytest.raises(AppError) as exc2:
        await execute_tool(tool, WebSearchInput(query="test"), ctx_ok_agent)
    assert exc2.value.code == "TOOL_UNAVAILABLE"


def test_research_approval_interrupt_partial_failure_and_monitor(client: TestClient) -> None:
    headers_u1 = {"Authorization": "Bearer u1"}
    headers_u2 = {"Authorization": "Bearer u2"}

    # Upload a doc so knowledge branch retrieves real owned evidence
    up = client.post(
        "/api/documents",
        files={"file": ("rag.md", b"# RAG\n\nRAG reduces hallucinations.", "text/markdown")},
        headers=headers_u1,
    )
    assert up.status_code == 201

    # Create task requesting both documents and web
    create = client.post(
        "/api/research",
        json={"objective": "Compare RAG and fine-tuning", "use_documents": True, "use_web": True},
        headers=headers_u1,
    )
    assert create.status_code == 201
    task_id = create.json()["id"]

    # Other user cannot view u1's task
    assert client.get(f"/api/research/{task_id}", headers=headers_u2).status_code == 404

    # Plan
    planned = client.post(f"/api/research/{task_id}/plan", headers=headers_u1)
    assert planned.status_code == 200
    assert planned.json()["status"] == "planned"
    assert len(planned.json()["plan"]["subtasks"]) == 2

    # First run pauses for approval because both docs & web are enabled
    run1 = client.post(f"/api/research/{task_id}/run", headers=headers_u1)
    assert run1.status_code == 200
    assert run1.json()["status"] == "waiting_approval"

    # Approve and run: web fails (no live Tavily network), knowledge succeeds -> completed_with_gaps
    approved = client.post(
        f"/api/research/{task_id}/approve",
        json={"approved": True},
        headers=headers_u1,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] in ("completed", "completed_with_gaps")

    detail = client.get(f"/api/research/{task_id}", headers=headers_u1)
    assert detail.status_code == 200
    assert len(detail.json()["sources"]) >= 1
    assert len(detail.json()["events"]) >= 1

    # Replay events via SSE
    events_resp = client.get(f"/api/research/{task_id}/events", headers=headers_u1)
    assert events_resp.status_code == 200
    assert "event: plan_ready" in events_resp.text
    assert "event: done" in events_resp.text

    # Agent monitor reports real activity
    activity = client.get("/api/agents/activity", headers=headers_u1)
    assert activity.status_code == 200
    names = [a["agent_name"] for a in activity.json()["agents"]]
    assert "planner" in names
    assert "analysis" in names
