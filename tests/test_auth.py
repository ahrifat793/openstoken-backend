import logging
import re
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_admin, get_student
from app.core.config import Settings, settings
from app.core.security import create_token, read_token
from app.create_admin import NewAdmin, create_admin
from app.models import BlacklistedToken, OtpCode, User
from app.utils import email as email_util

EMAIL = "student@seu.edu.bd"
PASSWORD = "first-password"
API = "/api/v1/auth"


def register(client: TestClient, email: str = EMAIL):
    body = {"full_name": "Test Student", "email": email, "password": PASSWORD}
    return client.post(f"{API}/register", json=body)


def verify(client: TestClient, code: str):
    return client.post(f"{API}/verify-email", json={"email": EMAIL, "code": code})


def login(client: TestClient, password: str = PASSWORD):
    return client.post(f"{API}/login", json={"email": EMAIL, "password": password})


def reset(client: TestClient, code: str, password: str = "second-password"):
    body = {"email": EMAIL, "code": code, "new_password": password}
    return client.post(f"{API}/reset-password", json=body)


def logout(client: TestClient, tokens: dict):
    return client.post(
        f"{API}/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )


def refresh(client: TestClient, token: str):
    return client.post(f"{API}/refresh", json={"refresh_token": token})


def last_code(emails: list) -> str:
    return re.search(r"\b\d{4}\b", emails[-1][2]).group()


def other_code(code: str) -> str:
    return "0000" if code != "0000" else "1111"


def make_codes_older(db: Session, by: timedelta) -> None:
    for otp in db.scalars(select(OtpCode)):
        otp.created_at -= by
        otp.expires_at -= by
    db.commit()


@pytest.fixture
def user(client: TestClient, db: Session, emails: list) -> User:
    """A registered student with a confirmed email."""
    register(client)
    verify(client, last_code(emails))
    emails.clear()
    return db.scalar(select(User).where(User.email == EMAIL))


def test_full_path_from_registration_to_logout(client: TestClient, db: Session, emails: list):
    assert register(client).status_code == 201
    assert emails[0][0] == EMAIL
    assert login(client).status_code == 403  # email not confirmed yet

    assert verify(client, last_code(emails)).status_code == 200
    tokens = login(client).json()
    assert refresh(client, tokens["refresh_token"]).status_code == 200

    assert logout(client, tokens).status_code == 200
    assert logout(client, tokens).status_code == 401
    assert refresh(client, tokens["refresh_token"]).status_code == 401


# --- Registration ---


def test_registration_always_creates_a_student(client: TestClient, db: Session):
    body = {"full_name": " A ", "email": "New@SEU.edu.bd", "password": PASSWORD, "role": "admin"}
    response = client.post(f"{API}/register", json=body)
    assert response.status_code == 201
    user = db.scalar(select(User))
    assert (user.email, user.full_name, user.role) == ("new@seu.edu.bd", "A", "student")
    assert PASSWORD not in user.password_hash


@pytest.mark.parametrize("email", ["a@gmail.com", "a@cse.seu.edu.bd", "a@seu.edu.bd.com", "seu"])
def test_other_emails_cannot_register_or_sign_in(client: TestClient, email: str):
    assert register(client, email).status_code == 422
    response = client.post(f"{API}/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 422


def test_short_password_is_rejected_and_not_repeated(client: TestClient):
    body = {"full_name": "A", "email": EMAIL, "password": "abc1234"}
    response = client.post(f"{API}/register", json=body)
    assert response.status_code == 422
    assert "abc1234" not in response.text


def test_registering_again_does_not_change_the_account(client: TestClient, db: Session):
    register(client)
    before = db.scalar(select(User.password_hash))
    body = {"full_name": "Attacker", "email": EMAIL, "password": "another-password"}
    assert client.post(f"{API}/register", json=body).status_code == 409
    assert db.scalar(select(User.password_hash)) == before


# --- Codes ---


def test_code_stops_working_after_five_wrong_tries(client: TestClient, emails: list):
    register(client)
    code = last_code(emails)
    for _ in range(5):
        assert verify(client, other_code(code)).status_code == 400
    assert verify(client, code).status_code == 400


def test_code_still_works_after_four_wrong_tries(client: TestClient, emails: list):
    register(client)
    code = last_code(emails)
    for _ in range(4):
        verify(client, other_code(code))
    assert verify(client, code).status_code == 200


def test_code_expires_after_five_minutes(client: TestClient, db: Session, emails: list):
    register(client)
    make_codes_older(db, timedelta(minutes=5))
    assert verify(client, last_code(emails)).status_code == 400


def test_code_works_only_once(client: TestClient, user: User, emails: list):
    client.post(f"{API}/forgot-password", json={"email": EMAIL})
    code = last_code(emails)
    assert reset(client, code).status_code == 200
    assert reset(client, code, "third-password").status_code == 400


def test_code_is_not_stored_as_plain_text(client: TestClient, db: Session, emails: list):
    register(client)
    assert len(db.scalar(select(OtpCode.code_hash))) == 64


def test_new_code_replaces_the_old_one_after_a_minute(
    client: TestClient, db: Session, emails: list
):
    register(client)
    body = {"email": EMAIL, "purpose": "email_verification"}
    client.post(f"{API}/resend-otp", json=body)
    assert len(emails) == 1  # too soon

    make_codes_older(db, timedelta(seconds=61))
    client.post(f"{API}/resend-otp", json=body)
    assert len(emails) == 2
    old, new = (re.search(r"\b\d{4}\b", email[2]).group() for email in emails)
    if old != new:
        assert verify(client, old).status_code == 400
    assert verify(client, new).status_code == 200


def test_at_most_ten_codes_a_day(client: TestClient, db: Session, emails: list):
    register(client)
    for _ in range(12):
        make_codes_older(db, timedelta(minutes=2))
        client.post(f"{API}/resend-otp", json={"email": EMAIL, "purpose": "email_verification"})
    assert len(emails) == 10


def test_code_for_one_purpose_does_not_work_for_another(client: TestClient, emails: list):
    register(client)
    assert reset(client, last_code(emails)).status_code == 400


# --- Password reset ---


def test_forgot_password_does_not_reveal_who_has_an_account(
    client: TestClient, user: User, emails: list
):
    known = client.post(f"{API}/forgot-password", json={"email": EMAIL})
    unknown = client.post(f"{API}/forgot-password", json={"email": "nobody@seu.edu.bd"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert [email[0] for email in emails] == [EMAIL]


def test_reset_password_signs_out_everywhere(client: TestClient, user: User, emails: list):
    old = login(client).json()
    client.post(f"{API}/forgot-password", json={"email": EMAIL})
    assert reset(client, last_code(emails)).status_code == 200

    assert refresh(client, old["refresh_token"]).status_code == 401
    assert logout(client, old).status_code == 401
    assert login(client).status_code == 401
    assert login(client, "second-password").status_code == 200


def test_reset_password_unlocks_and_confirms_the_account(client: TestClient, emails: list):
    register(client)
    for _ in range(5):
        login(client, "wrong")
    client.post(f"{API}/forgot-password", json={"email": EMAIL})
    reset(client, last_code(emails))
    assert login(client, "second-password").status_code == 200


# --- Login ---


def test_wrong_email_and_wrong_password_look_the_same(client: TestClient, user: User):
    wrong_password = login(client, "wrong")
    body = {"email": "nobody@seu.edu.bd", "password": PASSWORD}
    wrong_email = client.post(f"{API}/login", json=body)
    assert wrong_password.status_code == wrong_email.status_code == 401
    assert wrong_password.json() == wrong_email.json()


def test_five_wrong_passwords_lock_login_for_fifteen_minutes(
    client: TestClient, db: Session, user: User
):
    for _ in range(4):
        assert login(client, "wrong").status_code == 401
    assert login(client, "wrong").status_code == 429
    locked = login(client)
    assert locked.status_code == 429
    assert "15 minutes" in locked.json()["message"]

    user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert login(client).status_code == 200


def test_right_password_starts_the_count_again(client: TestClient, user: User):
    for _ in range(4):
        login(client, "wrong")
    assert login(client).status_code == 200
    assert login(client, "wrong").status_code == 401


def test_inactive_user_is_shut_out_at_once(client: TestClient, db: Session, user: User):
    tokens = login(client).json()
    user.status = "inactive"
    db.commit()
    assert login(client).status_code == 403
    assert refresh(client, tokens["refresh_token"]).status_code == 401
    assert logout(client, tokens).status_code == 401


# --- Tokens ---


def test_each_token_works_only_for_its_own_job(client: TestClient, user: User):
    tokens = login(client).json()
    assert refresh(client, tokens["access_token"]).status_code == 401
    swapped = {
        "access_token": tokens["refresh_token"],
        "refresh_token": tokens["access_token"],
    }
    assert logout(client, swapped).status_code == 401


def test_fake_and_expired_tokens_are_rejected(user: User):
    good = jwt.decode(create_token(user.id, "access"), options={"verify_signature": False})
    fake = jwt.encode(good, "another-key-that-is-32-characters-long", algorithm="HS256")
    unsigned = jwt.encode(good, None, algorithm="none")
    past = datetime.now(UTC) - timedelta(minutes=1)
    expired = jwt.encode({**good, "exp": past}, settings.jwt_secret_key, algorithm="HS256")
    for token in (fake, unsigned, expired, "", "abc"):
        assert read_token(token, "access") is None


def test_logout_needs_a_token(client: TestClient):
    response = client.post(f"{API}/logout", json={"refresh_token": "x"})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_logout_clears_expired_tokens_from_the_blacklist(
    client: TestClient, db: Session, user: User
):
    first, second = login(client).json(), login(client).json()
    logout(client, first)
    for token in db.scalars(select(BlacklistedToken)):
        token.expires_at = datetime.now(UTC) - timedelta(days=1)
    db.commit()
    logout(client, second)
    assert db.scalar(select(func.count()).select_from(BlacklistedToken)) == 2


# --- Roles, first admin and email ---


def test_student_and_admin_checks():
    student, admin = User(role="student"), User(role="admin")
    assert get_student(student) is student
    assert get_admin(admin) is admin
    for check, wrong_user in ((get_admin, student), (get_student, admin)):
        with pytest.raises(HTTPException) as error:
            check(wrong_user)
        assert error.value.status_code == 403


def test_first_admin_can_sign_in(client: TestClient, db: Session):
    create_admin(db, NewAdmin(full_name="Admin", email=EMAIL, password=PASSWORD))
    assert db.scalar(select(User.role)) == "admin"
    assert login(client).status_code == 200


def test_email_uses_an_encrypted_connection(monkeypatch: pytest.MonkeyPatch):
    calls = []

    class FakeServer:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def __getattr__(self, name):
            return lambda *args, **kwargs: calls.append(name)

    monkeypatch.setattr(email_util.smtplib, "SMTP", FakeServer)
    for name, value in {"smtp_host": "mail", "smtp_user": "a@b.c", "smtp_password": "x"}.items():
        monkeypatch.setattr(settings, name, value)
    email_util.send_email(EMAIL, "Hello", "Text")
    assert calls == ["starttls", "login", "send_message"]


def test_email_failure_is_logged_without_the_code(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    def no_connection(*args, **kwargs):
        raise OSError("no connection")

    monkeypatch.setattr(email_util.smtplib, "SMTP", no_connection)
    monkeypatch.setattr(settings, "smtp_host", "mail")
    monkeypatch.setattr(email_util.logger, "propagate", True)
    with caplog.at_level(logging.ERROR):
        email_util.send_email(EMAIL, "Hello", "Your code is 4821")
    assert "Could not send" in caplog.text
    assert "4821" not in caplog.text


def test_production_does_not_start_without_email():
    needed = {"database_url": "x", "jwt_secret_key": "x" * 32, "app_env": "production"}
    with pytest.raises(ValidationError, match="Email settings are required"):
        Settings(_env_file=None, smtp_host=None, smtp_user=None, smtp_password=None, **needed)
