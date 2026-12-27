from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from app.schemas.common import FullName, NewPassword, UniversityEmail

OtpPurpose = Literal["email_verification", "password_reset"]
OtpCode = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}$")]


class RegisterRequest(BaseModel):
    full_name: FullName
    email: UniversityEmail
    password: NewPassword


class VerifyEmailRequest(BaseModel):
    email: UniversityEmail
    code: OtpCode


class ResendOtpRequest(BaseModel):
    email: UniversityEmail
    purpose: OtpPurpose


class LoginRequest(BaseModel):
    email: UniversityEmail
    # No minimum here: a wrong password should fail as wrong, whatever its length
    password: Annotated[str, StringConstraints(max_length=128)]


class RefreshRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: UniversityEmail


class ResetPasswordRequest(BaseModel):
    email: UniversityEmail
    code: OtpCode
    new_password: NewPassword


class AccessToken(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class LoginTokens(AccessToken):
    refresh_token: str
