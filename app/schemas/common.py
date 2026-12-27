from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

EMAIL_DOMAIN = "@seu.edu.bd"


def check_university_email(email: str) -> str:
    email = email.lower()
    if not email.endswith(EMAIL_DOMAIN):
        raise ValueError(f"Use your {EMAIL_DOMAIN} email")
    return email


UniversityEmail = Annotated[EmailStr, AfterValidator(check_university_email)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
NewPassword = Annotated[str, StringConstraints(min_length=8, max_length=128)]
# Extra spaces are removed, so "Data  structures" and "Data structures" are the same text
ShortText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
    AfterValidator(lambda text: " ".join(text.split())),
]
# The largest number a BIGINT column can hold
RowId = Annotated[int, Field(ge=1, le=2**63 - 1)]


class FromModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Changes(BaseModel):
    """Only the fields that were sent are changed. Unknown or fixed fields, like email, fail."""

    model_config = ConfigDict(extra="forbid")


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
