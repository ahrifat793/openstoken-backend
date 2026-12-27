import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.common import FullName, NewPassword


def check_phone(phone: str) -> str | None:
    """An empty phone number removes the saved one."""
    if phone and not re.fullmatch(r"\+?[0-9][0-9 -]{5,18}", phone):
        raise ValueError("Enter a valid phone number")
    return phone or None


def remove_repeats(texts: list[str]) -> list[str]:
    return list(dict.fromkeys(texts))


# Extra spaces are removed, so "Data  structures" and "Data structures" are the same skill
ShortText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
    AfterValidator(lambda text: " ".join(text.split())),
]
Phone = Annotated[str, StringConstraints(strip_whitespace=True), AfterValidator(check_phone)]
SkillLevel = Literal["beginner", "intermediate", "advanced"]
Language = Literal["en", "bn"]


class FromModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Changes(BaseModel):
    """Only the fields that were sent are changed. Unknown or fixed fields, like email, fail."""

    model_config = ConfigDict(extra="forbid")


class DepartmentOut(FromModel):
    id: int
    name: str
    short_name: str


class SkillOut(FromModel):
    id: int
    name: str


class ProfileOut(FromModel):
    id: int
    full_name: str
    email: str
    phone: str | None
    photo_url: str | None
    department: DepartmentOut | None
    role: Literal["student", "admin"]
    joined_at: datetime = Field(validation_alias="created_at")
    # Only students earn points
    rating_points: int | None = None


class ProfileChanges(Changes):
    # The None defaults only mean "not sent". The name itself can't be null.
    full_name: FullName = None
    department_id: int | None = None
    phone: Phone | None = None


class ChangePasswordRequest(BaseModel):
    current_password: Annotated[str, StringConstraints(max_length=128)]
    new_password: NewPassword


class SettingsOut(FromModel):
    dark_mode: bool
    language: Language
    email_notification: bool


class SettingsChanges(Changes):
    dark_mode: bool = None
    language: Language = None
    email_notification: bool = None


class StudentSkillItem(FromModel):
    name: ShortText
    level: SkillLevel = "beginner"


class StudentProfileIn(BaseModel):
    current_year: int = Field(ge=1, le=6)
    current_semester: int = Field(ge=1, le=12)
    skills: list[StudentSkillItem] = Field(default=[], max_length=30)
    interests: Annotated[list[ShortText], AfterValidator(remove_repeats)] = Field(
        default=[], max_length=20
    )
    career_goal: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
        | None
    ) = None


class StudentProfileOut(BaseModel):
    # False until the student saves the form for the first time
    is_filled: bool
    current_year: int | None = None
    current_semester: int | None = None
    skills: list[StudentSkillItem] = []
    interests: list[str] = []
    career_goal: str | None = None
