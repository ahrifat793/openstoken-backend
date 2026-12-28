import asyncio
import json
import os
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx2
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from openai import OpenAI
from sqlalchemy import Connection, Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

from alembic import command
from app.ai import client as ai_client
from app.ai import jobs, safety
from app.api.deps import get_db
from app.core.config import settings
from app.core.security import create_token
from app.main import app
from app.models import User
from app.services import ai_jobs


def alembic_config(connection: Connection) -> Config:
    config = Config("alembic.ini")
    config.attributes["connection"] = connection
    return config


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """A separate database with all the tables, dropped after the test run."""
    url = make_url(settings.database_url)
    # TEST_RUN lets several test runs work at the same time, each with its own database
    test_url = url.set(database=f"{url.database}_test{os.getenv('TEST_RUN', '')}")
    drop = text(f'DROP DATABASE IF EXISTS "{test_url.database}" WITH (FORCE)')

    server = create_engine(url, isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(drop)
        connection.execute(text(f'CREATE DATABASE "{test_url.database}"'))

    test_engine = create_engine(test_url)
    with test_engine.begin() as connection:
        command.upgrade(alembic_config(connection), "head")
    yield test_engine
    test_engine.dispose()

    with server.connect() as connection:
        connection.execute(drop)
    server.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session whose changes are undone after each test, even committed ones."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def make_user(db: Session) -> Callable[..., tuple[User, dict[str, str]]]:
    """Creates a signed-in user, returned with the headers for their requests."""

    def make(email: str = "someone@seu.edu.bd", **values) -> tuple[User, dict[str, str]]:
        defaults = {"full_name": "Test User", "password_hash": "x", "is_email_verified": True}
        # Slightly in the past, because a token must be newer than the password
        past = datetime.now(UTC) - timedelta(minutes=1)
        user = User(email=email, password_changed_at=past, **(defaults | values))
        db.add(user)
        db.commit()
        return user, {"Authorization": f"Bearer {create_token(user.id, 'access')}"}

    return make


@pytest.fixture(autouse=True)
def uploads(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Uploaded files go to a temporary folder."""
    monkeypatch.setattr(settings, "upload_dir", tmp_path)
    return tmp_path


@pytest.fixture(autouse=True)
def emails(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, str]]:
    """Catches every email as (to, subject, body), so tests never send a real one."""
    sent = []
    for service in ("auth", "users", "ai_jobs", "reminders"):
        monkeypatch.setattr(
            f"app.services.{service}.send_email", lambda *email: sent.append(email)
        )
    return sent


@pytest.fixture(autouse=True)
def no_background_reminders(monkeypatch: pytest.MonkeyPatch) -> None:
    """They use the real database, so they must never run in a test."""
    monkeypatch.setattr("app.main.run_reminders", lambda: asyncio.sleep(0))


class FakeOpenAI:
    """Answers like OpenAI over HTTP, so tests never cost money. Set the fields to change it."""

    def __init__(self) -> None:
        self.requests: list[dict] = []  # Everything that was sent to OpenAI
        self.pieces = ["Start ", "with ", "Python."]
        self.last_event: dict | None = {"type": "response.completed", "response": {}}
        self.flagged: list[str] = []
        self.error: tuple[int, dict] | None = None
        # Answers in a fixed shape, one for each request. The last one is used again.
        self.answers: list[dict | str] = []
        self.status = "completed"

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if request.url.path.endswith("/moderations"):
            result = {"flagged": bool(self.flagged), "categories": dict.fromkeys(self.flagged, True)}
            return httpx2.Response(200, json={"id": "m", "model": "m", "results": [result]})
        if self.error:
            status, error = self.error
            return httpx2.Response(status, json={"error": error})
        if not body.get("stream"):
            answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
            if answer == "refusal":
                part = {"type": "refusal", "refusal": "No"}
            else:
                text = answer if isinstance(answer, str) else json.dumps(answer)
                part = {"type": "output_text", "text": text, "annotations": []}
            message = {"id": "x", "type": "message", "role": "assistant", "status": self.status}
            output = [message | {"content": [part]}]
            return httpx2.Response(200, json={"id": "r", "status": self.status, "output": output})
        events = [{"type": "response.output_text.delta", "delta": piece} for piece in self.pieces]
        events += [self.last_event] if self.last_event else []
        lines = [f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events]
        return httpx2.Response(
            200, text="".join(lines), headers={"content-type": "text/event-stream"}
        )


@pytest.fixture(autouse=True)
def fake_openai(monkeypatch: pytest.MonkeyPatch) -> FakeOpenAI:
    fake = FakeOpenAI()
    http_client = httpx2.Client(transport=httpx2.MockTransport(fake.answer))
    openai = OpenAI(api_key="test", max_retries=0, http_client=http_client)
    for module in (ai_client, safety):
        monkeypatch.setattr(module, "get_client", lambda: openai)
    monkeypatch.setattr(ai_jobs, "last_alert", None)
    return fake


@pytest.fixture
def jobs_run_now(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """AI jobs finish before the request does, and use the database session of the test."""

    class Now:
        def submit(self, function: Callable, *args) -> None:
            function(*args)

    monkeypatch.setattr(jobs, "workers", Now())
    monkeypatch.setattr(ai_jobs, "SessionLocal", lambda: nullcontext(db))
