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
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_settings() -> Settings:
        return Settings(allowed_emails="allowed@example.com")

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "TokenPlatter.ai"
    assert data["database"] == "ok"


def test_dashboard_requires_auth(client: TestClient) -> None:
    response = client.get("/api/dashboard")
    assert response.status_code == 401
    data = response.json()
    assert data["code"] == "UNAUTHORIZED"
    assert "requestId" in data


def test_dashboard_rejects_non_allowlisted_email(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_verify(token: str, settings: Settings) -> dict[str, Any]:
        return {"uid": "user-2", "email": "blocked@example.com", "name": "Blocked"}

    monkeypatch.setattr("app.core.security.verify_firebase_token", fake_verify)
    response = client.get("/api/dashboard", headers={"Authorization": "Bearer fake-token"})
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


def test_dashboard_returns_real_empty_counts(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_verify(token: str, settings: Settings) -> dict[str, Any]:
        return {"uid": "user-1", "email": "allowed@example.com", "name": "Test User"}

    monkeypatch.setattr("app.core.security.verify_firebase_token", fake_verify)
    response = client.get("/api/dashboard", headers={"Authorization": "Bearer valid-token"})
    assert response.status_code == 200
    data = response.json()
    assert data["user_email"] == "allowed@example.com"
    assert data["counts"] == {
        "total_tasks": 0,
        "completed_tasks": 0,
        "documents": 0,
        "reports": 0,
        "conversations": 0,
    }
    assert data["tokens_today"] == []


def test_dev_auth_bypass_allows_local_access(db_session: Session) -> None:
    app = create_app()

    def _override_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_settings() -> Settings:
        return Settings(dev_auth_bypass=True)

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    with TestClient(app) as dev_client:
        health = dev_client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["dev_auth_bypass"] is True

        dash = dev_client.get("/api/dashboard")
        assert dash.status_code == 200
        assert dash.json()["user_email"] == "dev@localhost"
