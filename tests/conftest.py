import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

from alembic import command
from app.api.deps import get_db
from app.core.config import settings
from app.core.security import create_token
from app.main import app
from app.models import User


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
    for service in ("auth", "users"):
        monkeypatch.setattr(
            f"app.services.{service}.send_email", lambda *email: sent.append(email)
        )
    return sent
