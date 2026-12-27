from fastapi import APIRouter, BackgroundTasks, status

from app.api.deps import CurrentToken, SessionDep
from app.schemas.auth import (
    AccessToken,
    ForgotPasswordRequest,
    LoginRequest,
    LoginTokens,
    RefreshRequest,
    RegisterRequest,
    ResendOtpRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)
from app.schemas.common import Message
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])

CODE_SENT = Message(
    message="If this account can get a code, it is on its way. Wait a minute before asking again."
)


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: SessionDep, tasks: BackgroundTasks) -> Message:
    auth_service.register(
        db, tasks, full_name=body.full_name, email=body.email, password=body.password
    )
    return Message(message="Account created. Check your email for the code.")


@router.post("/verify-email")
def verify_email(body: VerifyEmailRequest, db: SessionDep) -> Message:
    auth_service.verify_email(db, email=body.email, code=body.code)
    return Message(message="Email confirmed. You can sign in now.")


@router.post("/resend-otp")
def resend_otp(body: ResendOtpRequest, db: SessionDep, tasks: BackgroundTasks) -> Message:
    auth_service.send_otp(db, tasks, email=body.email, purpose=body.purpose)
    return CODE_SENT


@router.post("/login")
def login(body: LoginRequest, db: SessionDep) -> LoginTokens:
    return auth_service.login(db, email=body.email, password=body.password)


@router.post("/refresh")
def refresh(body: RefreshRequest, db: SessionDep) -> AccessToken:
    return AccessToken(access_token=auth_service.refresh_access_token(db, body.refresh_token))


@router.post("/logout")
def logout(body: RefreshRequest, db: SessionDep, token: CurrentToken) -> Message:
    auth_service.logout(db, token, body.refresh_token)
    return Message(message="Signed out.")


@router.post("/forgot-password")
def forgot_password(body: ForgotPasswordRequest, db: SessionDep, tasks: BackgroundTasks) -> Message:
    auth_service.send_otp(db, tasks, email=body.email, purpose="password_reset")
    return CODE_SENT


@router.post("/reset-password")
def reset_password(body: ResetPasswordRequest, db: SessionDep) -> Message:
    auth_service.reset_password(
        db, email=body.email, code=body.code, new_password=body.new_password
    )
    return Message(message="Password changed. Sign in with the new one.")
