import math
from datetime import UTC, datetime, timedelta

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import security
from app.core.security import Token, TokenType
from app.models import BlacklistedToken, OtpCode, User
from app.schemas.auth import LoginTokens, OtpPurpose
from app.utils.email import send_email

OTP_LIFETIME = timedelta(minutes=5)
OTP_MAX_ATTEMPTS = 5
OTP_WAIT = timedelta(minutes=1)
# A 4-digit code could be guessed in a day if new codes were unlimited
OTP_MAX_PER_DAY = 10

LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCK = timedelta(minutes=15)

EMAIL_TEXT = {
    "email_verification": ("Confirm your email", "Your code to confirm your email is"),
    "password_reset": ("Reset your password", "Your code to reset your password is"),
}


def get_user_by_email(db: Session, email: str, *, lock: bool = False) -> User | None:
    """With lock=True, other requests for this user wait, so attempts are counted correctly."""
    query = select(User).where(User.email == email)
    return db.scalar(query.with_for_update() if lock else query)


# --- Registration and codes ---


def register(
    db: Session, tasks: BackgroundTasks, *, full_name: str, email: str, password: str
) -> None:
    user = User(full_name=full_name, email=email, password_hash=security.hash_password(password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "An account with this email already exists. Sign in or reset your password.",
        ) from None
    create_otp(db, tasks, user, "email_verification")
    db.commit()


def send_otp(db: Session, tasks: BackgroundTasks, *, email: str, purpose: OtpPurpose) -> None:
    """Send a new code if this account may have one.

    The caller gets the same answer either way, so nobody can find out who has an account.
    """
    user = get_user_by_email(db, email, lock=True)
    if user is None or user.status != "active":
        return
    if purpose == "email_verification" and user.is_email_verified:
        return

    now = datetime.now(UTC)
    sent = db.scalars(
        select(OtpCode.created_at)
        .where(
            OtpCode.user_id == user.id,
            OtpCode.purpose == purpose,
            OtpCode.created_at > now - timedelta(days=1),
        )
        .order_by(OtpCode.created_at.desc())
    ).all()
    if len(sent) >= OTP_MAX_PER_DAY or (sent and sent[0] > now - OTP_WAIT):
        return

    create_otp(db, tasks, user, purpose)
    db.commit()


def create_otp(db: Session, tasks: BackgroundTasks, user: User, purpose: OtpPurpose) -> None:
    now = datetime.now(UTC)
    code = security.generate_otp()
    db.add(
        OtpCode(
            user_id=user.id,
            code_hash=security.hash_otp(code, user.id, purpose),
            purpose=purpose,
            created_at=now,
            expires_at=now + OTP_LIFETIME,
        )
    )
    subject, text = EMAIL_TEXT[purpose]
    tasks.add_task(send_email, user.email, subject, f"{text} {code}. It works for 5 minutes.")


def use_otp(db: Session, *, email: str, purpose: OtpPurpose, code: str) -> User:
    """Check the code and mark it as used. Only the newest code of a user can work."""
    wrong_code = HTTPException(
        status.HTTP_400_BAD_REQUEST, "The code is wrong or has expired. Try again or get a new one."
    )
    user = get_user_by_email(db, email, lock=True)
    if user is None:
        raise wrong_code

    now = datetime.now(UTC)
    otp = db.scalar(
        select(OtpCode)
        .where(OtpCode.user_id == user.id, OtpCode.purpose == purpose)
        .order_by(OtpCode.created_at.desc())
        .limit(1)
    )
    if (
        otp is None
        or otp.used_at is not None
        or otp.expires_at <= now
        or otp.attempt_count >= OTP_MAX_ATTEMPTS
    ):
        raise wrong_code
    if not security.verify_otp(code, user.id, purpose, otp.code_hash):
        otp.attempt_count += 1
        db.commit()
        raise wrong_code

    otp.used_at = now
    return user


def verify_email(db: Session, *, email: str, code: str) -> None:
    user = use_otp(db, email=email, purpose="email_verification", code=code)
    user.is_email_verified = True
    db.commit()


def reset_password(db: Session, *, email: str, code: str, new_password: str) -> None:
    user = use_otp(db, email=email, purpose="password_reset", code=code)
    set_password(user, new_password)
    # The code went to this address, so the email is confirmed as well
    user.is_email_verified = True
    user.failed_login_count = 0
    user.locked_until = None
    db.commit()


def set_password(user: User, password: str) -> None:
    """Change the password. Every token given out before this moment stops working."""
    user.password_hash = security.hash_password(password)
    user.password_changed_at = datetime.now(UTC)


# --- Login and tokens ---


def login(db: Session, *, email: str, password: str) -> LoginTokens:
    wrong_login = HTTPException(status.HTTP_401_UNAUTHORIZED, "The email or password is wrong.")
    user = get_user_by_email(db, email, lock=True)
    if user is None:
        security.verify_password(password, security.UNUSABLE_HASH)
        raise wrong_login

    check_password(db, user, password, wrong_login)
    db.commit()

    if not user.is_email_verified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Confirm your email before you sign in.")
    if user.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is inactive.")
    return create_login_tokens(user)


def create_login_tokens(user: User) -> LoginTokens:
    return LoginTokens(
        access_token=security.create_token(user.id, "access"),
        refresh_token=security.create_token(user.id, "refresh"),
    )


def check_password(db: Session, user: User, password: str, wrong: HTTPException) -> None:
    """Raise `wrong` if the password is wrong, and lock the account after too many tries.

    The caller must have locked the user's row, so that tries at the same time are all counted.
    """
    now = datetime.now(UTC)
    if user.locked_until and user.locked_until > now:
        raise login_locked(user.locked_until - now)

    if not security.verify_password(password, user.password_hash):
        user.failed_login_count += 1
        locked = user.failed_login_count >= LOGIN_MAX_ATTEMPTS
        if locked:
            user.failed_login_count = 0
            user.locked_until = now + LOGIN_LOCK
        db.commit()
        raise login_locked(LOGIN_LOCK) if locked else wrong

    user.failed_login_count = 0
    user.locked_until = None


def change_password(
    db: Session, user: User, *, current_password: str, new_password: str
) -> LoginTokens:
    """Every old token stops working. The new ones keep this device signed in."""
    # Not 401: the frontend reads that as "signed out"
    wrong = HTTPException(status.HTTP_400_BAD_REQUEST, "The current password is wrong.")
    db.refresh(user, with_for_update=True)
    check_password(db, user, current_password, wrong)
    set_password(user, new_password)
    db.commit()
    return create_login_tokens(user)


def login_locked(wait: timedelta) -> HTTPException:
    minutes = math.ceil(wait.total_seconds() / 60)
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Too many wrong passwords. Try again in {minutes} minutes.",
    )


def authenticate(db: Session, raw_token: str, token_type: TokenType) -> tuple[User, Token]:
    """Return the owner of a token, or raise 401 if the token no longer gives access."""
    signed_out = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Sign in to continue.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    token = security.read_token(raw_token, token_type)
    if token is None:
        raise signed_out
    if db.scalar(select(BlacklistedToken.id).where(BlacklistedToken.jti == token.jti)):
        raise signed_out
    user = db.get(User, token.user_id)
    if user is None or user.status != "active" or token.issued_at < user.password_changed_at:
        raise signed_out
    return user, token


def refresh_access_token(db: Session, refresh_token: str) -> str:
    user, _ = authenticate(db, refresh_token, "refresh")
    return security.create_token(user.id, "access")


def logout(db: Session, access_token: Token, refresh_token: str) -> None:
    """Block both tokens, and clear blocked tokens that have expired anyway."""
    tokens = [access_token]
    refresh = security.read_token(refresh_token, "refresh")
    if refresh and refresh.user_id == access_token.user_id:
        tokens.append(refresh)
    db.execute(
        insert(BlacklistedToken)
        .values(
            [
                {
                    "user_id": token.user_id,
                    "jti": token.jti,
                    "token_type": token.type,
                    "expires_at": token.expires_at,
                }
                for token in tokens
            ]
        )
        .on_conflict_do_nothing(index_elements=["jti"])
    )
    db.execute(delete(BlacklistedToken).where(BlacklistedToken.expires_at < func.now()))
    db.commit()
