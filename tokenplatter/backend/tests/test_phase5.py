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
from app.main import create_app
from app.rag.vector_store import VectorCandidate
from app.reports.exporter import export_markdown, generate_pdf
from app.services import rag_service


class FakeEmbedder:
    def count_tokens(self, text: str) -> int:
        return max(1, len(text) // 4)

    async def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [[0.9, 0.1, 0.0] for _ in texts]

    async def embed_query(self, text: str) -> list[float]:
        return [0.9, 0.1, 0.0]

    async def rerank(self, query: str, documents: list[str]) -> list[float]:
        return [0.95 for _ in documents]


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
            VectorCandidate(chunk_id=cid, text=doc, metadata=meta, cosine_similarity=0.92)
            for cid, (_emb, doc, meta) in self.items.items()
            if meta.get("user_id") == user_id
        ][:n_results]

    def delete_document_vectors(
        self, user_id: str, document_id: str, index_version: int | None = None
    ) -> None:
        return None


class FakePhase5LLM:
    async def verify_models(self) -> dict[str, bool]:
        return {"openai/gpt-oss-120b": True, "openai/gpt-oss-20b": True}

    async def generate_text(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse("Verified section content.", request.model, 15, 10, 8, "stop")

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
            return schema_model.model_validate(
                {
                    "goal": "Evaluate RAG",
                    "subtasks": [
                        {
                            "id": "s1",
                            "title": "Check docs",
                            "agent": "knowledge",
                            "depends_on": [],
                            "queries": ["RAG"],
                        }
                    ],
                    "needs_web": False,
                    "needs_documents": True,
                    "clarifying_question": None,
                }
            ), LLMResponse("{}", request.model, 20, 15, 8, "stop")
        if schema_name == "research_analysis":
            return schema_model.model_validate(
                {
                    "summary": "RAG grounds answers.",
                    "claims": [
                        {"claim": "Supported claim.", "evidence_ids": ["s1"]},
                        {"claim": "Unsupported claim.", "evidence_ids": ["s99"]},
                    ],
                    "comparisons": ["RAG vs Baseline"],
                    "pros": ["Accurate"],
                    "cons": ["Latency"],
                    "gaps": [],
                }
            ), LLMResponse("{}", request.model, 30, 20, 10, "stop")
        if schema_name == "research_verification":
            return schema_model.model_validate(
                {
                    "results": [
                        {
                            "claim": "Supported claim.",
                            "status": "supported",
                            "reason": "Direct match.",
                            "evidence_ids": ["s1"],
                        },
                        {
                            "claim": "Unsupported claim.",
                            "status": "unsupported",
                            "reason": "No evidence.",
                            "evidence_ids": [],
                        },
                    ]
                }
            ), LLMResponse("{}", request.model, 25, 15, 9, "stop")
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
        )

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    app.dependency_overrides[get_llm_provider] = lambda: FakePhase5LLM()
    app.dependency_overrides[rag_service.get_embedding_provider] = lambda: fake_embedder
    app.dependency_overrides[rag_service.get_vector_store] = lambda: fake_store

    def fake_verify(token: str, settings: Settings) -> dict[str, Any]:
        if token == "u2":
            return {"uid": "u2", "email": "other@example.com", "name": "Other"}
        return {"uid": "u1", "email": "user@example.com", "name": "Tester"}

    monkeypatch.setattr("app.core.security.verify_firebase_token", fake_verify)
    with TestClient(app) as test_client:
        yield test_client


def test_exporters_markdown_and_pdf() -> None:
    md = "| Col1 | Col2 |\n| --- | --- |\n| A | https://example.com |"
    md_bytes = export_markdown("Test Report", md)
    assert b"TokenPlatter.ai" in md_bytes
    assert b"# Test Report" in md_bytes

    pdf_bytes = generate_pdf("Test Report", md)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 500


def test_verification_report_generation_and_exports(client: TestClient) -> None:
    headers_u1 = {"Authorization": "Bearer u1"}
    headers_u2 = {"Authorization": "Bearer u2"}

    client.post(
        "/api/documents",
        files={"file": ("doc.md", b"# RAG\n\nSupported claim in doc.", "text/markdown")},
        headers=headers_u1,
    )

    task_id = client.post(
        "/api/research",
        json={"objective": "Evaluate RAG", "use_documents": True, "use_web": False},
        headers=headers_u1,
    ).json()["id"]

    client.post(f"/api/research/{task_id}/plan", headers=headers_u1)
    run_resp = client.post(f"/api/research/{task_id}/run", headers=headers_u1)
    assert run_resp.status_code == 200
    assert run_resp.json()["status"] == "completed", run_resp.json()

    reports = client.get("/api/reports", headers=headers_u1)
    assert reports.status_code == 200
    assert len(reports.json()) == 1
    report_id = reports.json()[0]["id"]

    detail = client.get(f"/api/reports/{report_id}", headers=headers_u1)
    assert detail.status_code == 200
    md_content = detail.json()["content_markdown"]
    assert "Model-based verification (not proof)" in md_content
    assert "Unsupported claim." not in md_content

    # Isolation
    assert client.get(f"/api/reports/{report_id}", headers=headers_u2).status_code == 404

    # Exports
    exp_md = client.get(f"/api/reports/{report_id}/export?format=markdown", headers=headers_u1)
    assert exp_md.status_code == 200
    assert b"TokenPlatter.ai" in exp_md.content

    exp_pdf = client.get(f"/api/reports/{report_id}/export?format=pdf", headers=headers_u1)
    assert exp_pdf.status_code == 200
    assert exp_pdf.content.startswith(b"%PDF-")

    # Delete
    assert client.delete(f"/api/reports/{report_id}", headers=headers_u1).status_code == 204
