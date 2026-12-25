from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.database import Base, get_db
from app.main import create_app
from app.services import rag_service


class NoOpVectorStore:
    def upsert_chunks(
        self,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        return None

    def query_candidates(
        self,
        user_id: str,
        query_embedding: list[float],
        n_results: int = 20,
        document_id: str | None = None,
    ) -> list[Any]:
        return []

    def delete_document_vectors(
        self, user_id: str, document_id: str, index_version: int | None = None
    ) -> None:
        return None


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

    def _override_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_settings() -> Settings:
        return Settings(
            allowed_emails="user@example.com,other@example.com",
            upload_dir=str(tmp_path / "uploads"),
        )

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    app.dependency_overrides[rag_service.get_vector_store] = lambda: NoOpVectorStore()

    def fake_verify(token: str, settings: Settings) -> dict[str, Any]:
        if token == "u2":
            return {"uid": "u2", "email": "other@example.com", "name": "Other"}
        return {"uid": "u1", "email": "user@example.com", "name": "Tester"}

    monkeypatch.setattr("app.core.security.verify_firebase_token", fake_verify)
    with TestClient(app) as test_client:
        yield test_client


def test_settings_get_put_and_delete_data_isolation(client: TestClient) -> None:
    h1 = {"Authorization": "Bearer u1"}
    h2 = {"Authorization": "Bearer u2"}

    # Get defaults
    get_resp = client.get("/api/settings", headers=h1)
    assert get_resp.status_code == 200
    assert get_resp.json()["chunk_size"] == 1400

    # Update settings
    put_resp = client.put(
        "/api/settings",
        json={
            "theme": "light",
            "reasoning_effort": "high",
            "temperature": 0.4,
            "chunk_size": 1200,
            "chunk_overlap": 150,
            "top_k": 6,
            "min_score": 0.4,
            "route_models": {"analysis": "openai/gpt-oss-120b"},
        },
        headers=h1,
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["theme"] == "light"
    assert put_resp.json()["top_k"] == 6

    # Create conversations for u1 and u2
    c1 = client.post("/api/conversations", json={"title": "U1 Chat"}, headers=h1)
    c2 = client.post("/api/conversations", json={"title": "U2 Chat"}, headers=h2)
    assert c1.status_code == 201 and c2.status_code == 201

    # Delete u1 data must NOT affect u2
    del_resp = client.delete("/api/data", headers=h1)
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    assert client.get("/api/conversations", headers=h1).json() == []
    assert len(client.get("/api/conversations", headers=h2).json()) == 1
