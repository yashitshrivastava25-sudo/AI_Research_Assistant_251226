from collections.abc import AsyncIterator, Generator
from pathlib import Path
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
from app.rag.chunker import chunk_segments
from app.rag.citations import validate_and_strip_citations
from app.rag.extractor import ExtractedSegment, extract_segments
from app.rag.vector_store import VectorCandidate
from app.services import rag_service


class FakeEmbedder:
    def count_tokens(self, text: str) -> int:
        return max(1, len(text) // 4)

    async def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [[0.9, 0.1, 0.0] for _ in texts]

    async def embed_query(self, text: str) -> list[float]:
        return [0.9, 0.1, 0.0]

    async def rerank(self, query: str, documents: list[str]) -> list[float]:
        return [0.95 - i * 0.05 for i in range(len(documents))]


class InMemoryVectorStore:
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
        results: list[VectorCandidate] = []
        for cid, (_emb, doc, meta) in self.items.items():
            if meta.get("user_id") != user_id:
                continue
            if document_id is not None and meta.get("document_id") != document_id:
                continue
            results.append(
                VectorCandidate(
                    chunk_id=cid,
                    text=doc,
                    metadata=meta,
                    cosine_similarity=0.92,
                )
            )
        return results[:n_results]

    def delete_document_vectors(
        self, user_id: str, document_id: str, index_version: int | None = None
    ) -> None:
        to_delete = [
            cid
            for cid, (_, _, meta) in self.items.items()
            if meta.get("user_id") == user_id
            and meta.get("document_id") == document_id
            and (index_version is None or meta.get("index_version") == index_version)
        ]
        for cid in to_delete:
            del self.items[cid]


class FakeCitationLLM:
    async def verify_models(self) -> dict[str, bool]:
        return {"openai/gpt-oss-120b": True, "openai/gpt-oss-20b": True}

    async def generate_text(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse("rewritten query", request.model, 5, 3, 5, "stop")

    async def stream_text(self, request: LLMRequest) -> AsyncIterator[LLMStreamChunk]:
        # Includes valid [1] and invalid [99] marker to test stripping
        text = "RAG reduces hallucinations [1] and ignores [99]."
        yield LLMStreamChunk(delta=text)
        yield LLMStreamChunk(
            done=True,
            response=LLMResponse(text, request.model, 25, 10, 15, "stop"),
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
    db_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    app = create_app()
    fake_store = InMemoryVectorStore()
    fake_embedder = FakeEmbedder()

    def _override_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_settings() -> Settings:
        return Settings(
            allowed_emails="user@example.com",
            upload_dir=str(tmp_path / "uploads"),
        )

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    app.dependency_overrides[get_llm_provider] = lambda: FakeCitationLLM()
    app.dependency_overrides[rag_service.get_embedding_provider] = lambda: fake_embedder
    app.dependency_overrides[rag_service.get_vector_store] = lambda: fake_store

    def fake_verify(token: str, settings: Settings) -> dict[str, Any]:
        return {"uid": "u1", "email": "user@example.com", "name": "Tester"}

    monkeypatch.setattr("app.core.security.verify_firebase_token", fake_verify)
    with TestClient(app) as test_client:
        yield test_client


def test_csv_extraction_and_chunking_repeats_headers() -> None:
    csv_bytes = b"name,role,score\n" + b"\n".join(
        f"item{i},engineer,{i}".encode() for i in range(60)
    )
    segments, page_count = extract_segments(".csv", csv_bytes)
    assert page_count is None
    chunks = chunk_segments(segments, chunk_size=250, chunk_overlap=0, max_tokens=512)
    assert len(chunks) > 1
    assert all(c.text.startswith("Columns: name, role, score") for c in chunks)


def test_chunk_never_crosses_pdf_pages() -> None:
    segments = [
        ExtractedSegment(text="Page one content.", page=1),
        ExtractedSegment(text="Page two content.", page=2),
    ]
    chunks = chunk_segments(segments, chunk_size=1400, chunk_overlap=200)
    assert len(chunks) == 2
    assert chunks[0].page == 1
    assert chunks[1].page == 2


def test_validate_and_strip_citations() -> None:
    cleaned, used, unknown = validate_and_strip_citations(
        "Claim one [1] and bogus [5].",
        [{"index": 1, "document_name": "doc.md"}],
    )
    assert "[1]" in cleaned
    assert "[5]" not in cleaned
    assert len(used) == 1
    assert unknown == [5]


def test_upload_search_reindex_delete_and_knowledge_chat(client: TestClient) -> None:
    headers = {"Authorization": "Bearer u1"}

    # Upload markdown
    upload_resp = client.post(
        "/api/documents",
        files={"file": ("notes.md", b"# RAG\n\nRAG reduces hallucinations.", "text/markdown")},
        headers=headers,
    )
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["id"]
    assert upload_resp.json()["status"] == "ready"

    # Duplicate detection
    dup_resp = client.post(
        "/api/documents",
        files={"file": ("notes.md", b"# RAG\n\nRAG reduces hallucinations.", "text/markdown")},
        headers=headers,
    )
    assert dup_resp.status_code == 409

    # Search
    search_resp = client.post(
        "/api/search",
        json={"query": "hallucinations", "top_k": 4},
        headers=headers,
    )
    assert search_resp.status_code == 200
    assert len(search_resp.json()["hits"]) == 1

    # Knowledge Mode chat with citations
    conv_id = client.post(
        "/api/conversations",
        json={"title": "KB Chat", "mode": "knowledge"},
        headers=headers,
    ).json()["id"]
    chat_resp = client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"content": "Does RAG reduce hallucinations?"},
        headers=headers,
    )
    assert chat_resp.status_code == 200
    assert "RAG reduces hallucinations [1]" in chat_resp.text
    assert '"unknown_markers": [99]' in chat_resp.text

    # Re-index increments index_version
    reindex_resp = client.post(f"/api/documents/{doc_id}/reindex", headers=headers)
    assert reindex_resp.status_code == 200
    assert reindex_resp.json()["index_version"] == 2

    # Delete removes document
    del_resp = client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert del_resp.status_code == 204
