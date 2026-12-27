import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Semaphore
from typing import Literal

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

ALGORITHM = "HS256"

password_hasher = PasswordHash.recommended()
# Checked when the account does not exist, so that both cases take the same time
UNUSABLE_HASH = password_hasher.hash(secrets.token_hex())

# Each check needs 64 MB of memory and a lot of the processor, so the rest waits
hashing = Semaphore(4)

TokenType = Literal["access", "refresh"]


@dataclass(frozen=True)
class Token:
    user_id: int
    jti: uuid.UUID
    type: TokenType
    issued_at: datetime
    expires_at: datetime


def hash_password(password: str) -> str:
    with hashing:
        return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    with hashing:
        return password_hasher.verify(password, password_hash)


def generate_otp() -> str:
    return f"{secrets.randbelow(10_000):04d}"


def hash_otp(code: str, user_id: int, purpose: str) -> str:
    # Four digits are easy to guess from a plain hash, so the hash also needs the server's key.
    message = f"otp:{user_id}:{purpose}:{code}".encode()
    return hmac.new(settings.jwt_secret_key.encode(), message, hashlib.sha256).hexdigest()


def verify_otp(code: str, user_id: int, purpose: str, code_hash: str) -> bool:
    return hmac.compare_digest(hash_otp(code, user_id, purpose), code_hash)


def create_token(user_id: int, token_type: TokenType) -> str:
    lifetime = (
        timedelta(minutes=settings.access_token_minutes)
        if token_type == "access"
        else timedelta(days=settings.refresh_token_days)
    )
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "jti": str(uuid.uuid4()),
        "type": token_type,
        # Kept exact to the fraction of a second, to compare with password_changed_at
        "iat": now.timestamp(),
        "exp": now + lifetime,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=ALGORITHM)


def read_token(token: str, token_type: TokenType) -> Token | None:
    """Return the token's content, or None if it is fake, expired or of the other type."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "jti", "type", "iat", "exp"]},
        )
    except jwt.InvalidTokenError:
        return None
    if payload["type"] != token_type:
        return None
    return Token(
        user_id=int(payload["sub"]),
        jti=uuid.UUID(payload["jti"]),
        type=token_type,
        issued_at=datetime.fromtimestamp(payload["iat"], UTC),
        expires_at=datetime.fromtimestamp(payload["exp"], UTC),
    )
