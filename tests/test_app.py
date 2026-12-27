import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import Settings, settings
from app.main import app


def test_app_reaches_the_database(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"message": "ok"}


def test_tests_use_a_separate_database(db: Session):
    assert "_test" in db.scalar(text("SELECT current_database()"))


def test_docs_open(client: TestClient):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_unknown_address_uses_the_common_error_format(client: TestClient):
    response = client.get("/api/v1/nothing-here")
    assert response.status_code == 404
    assert response.json() == {"message": "Not Found", "errors": []}


def test_invalid_input_is_reported_without_repeating_it(client: TestClient):
    @app.get("/test-number")
    def number(value: int) -> int:
        return value

    try:
        response = client.get("/test-number", params={"value": "secret"})
    finally:
        app.router.routes.pop()

    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "value"
    assert "secret" not in response.text


def test_unexpected_error_hides_the_details(client: TestClient):
    def broken_db():
        raise RuntimeError("database password is 1234")

    app.dependency_overrides[get_db] = broken_db
    response = client.get("/health")
    assert response.status_code == 500
    assert response.json() == {"message": "Something went wrong. Please try again.", "errors": []}


def test_only_known_frontends_are_allowed(client: TestClient):
    known = settings.cors_origins[0]
    allowed = client.get("/health", headers={"Origin": known})
    blocked = client.get("/health", headers={"Origin": "https://example.com"})
    assert allowed.headers["access-control-allow-origin"] == known
    assert "access-control-allow-origin" not in blocked.headers


def test_app_does_not_start_without_a_database_address(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
