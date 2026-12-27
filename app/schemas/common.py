from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, StringConstraints

EMAIL_DOMAIN = "@seu.edu.bd"


def check_university_email(email: str) -> str:
    email = email.lower()
    if not email.endswith(EMAIL_DOMAIN):
        raise ValueError(f"Use your {EMAIL_DOMAIN} email")
    return email


UniversityEmail = Annotated[EmailStr, AfterValidator(check_university_email)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
NewPassword = Annotated[str, StringConstraints(min_length=8, max_length=128)]


class Message(BaseModel):
    message: str


class FieldError(BaseModel):
    field: str
    message: str


class ErrorResponse(BaseModel):
    """Every error the API returns has this shape."""

    message: str
    errors: list[FieldError] = []


class Page[T](BaseModel):
    """One page of a longer list."""

    items: list[T]
    total: int
    page: int
    size: int
