import re
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    StringConstraints,
    TypeAdapter,
)

EMAIL_DOMAIN = "@seu.edu.bd"


def check_university_email(email: str) -> str:
    email = email.lower()
    if not email.endswith(EMAIL_DOMAIN):
        raise ValueError(f"Use your {EMAIL_DOMAIN} email")
    return email


UniversityEmail = Annotated[EmailStr, AfterValidator(check_university_email)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
NewPassword = Annotated[str, StringConstraints(min_length=8, max_length=128)]


def one_line(max_length: int) -> Any:
    """Text without extra spaces: "Data  structures" and "Data structures" are the same."""
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length),
        AfterValidator(lambda text: " ".join(text.split())),
    ]


def check_link(link: str) -> str:
    """Only full http and https links, so a click can never run code."""
    if re.search(r"\s", link):
        raise ValueError("The link can't have spaces")
    if "." not in (http_url.validate_python(link).host or ""):
        raise ValueError("Enter a full link that starts with https://")
    return link


http_url = TypeAdapter(HttpUrl)
ShortText = one_line(100)
Link = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=1000), AfterValidator(check_link)
]
# An empty description is saved as no description
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=5000),
    AfterValidator(lambda text: text or None),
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
