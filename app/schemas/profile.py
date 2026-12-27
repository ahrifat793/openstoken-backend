import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.schemas.common import Changes, FromModel, FullName, NewPassword, RowId, ShortText


def check_phone(phone: str) -> str | None:
    """An empty phone number removes the saved one."""
    if phone and not re.fullmatch(r"\+?[0-9][0-9 -]{5,18}", phone):
        raise ValueError("Enter a valid phone number")
    return phone or None


def remove_repeats(texts: list[str]) -> list[str]:
    return list(dict.fromkeys(texts))


Phone = Annotated[str, StringConstraints(strip_whitespace=True), AfterValidator(check_phone)]
SkillLevel = Literal["beginner", "intermediate", "advanced"]
Language = Literal["en", "bn"]


class DepartmentOut(FromModel):
    id: int
    name: str
    short_name: str


class SkillOut(FromModel):
    id: int
    name: str


class UserInfo(FromModel):
    id: int
    full_name: str
    email: str
    phone: str | None
    photo_url: str | None
    department: DepartmentOut | None
    role: Literal["student", "admin"]
    joined_at: datetime = Field(validation_alias="created_at")


class ProfileCourse(FromModel):
    course_code: str
    course_name: str
    semester_no: int
    is_completed: bool


class ProfileOut(UserInfo):
    rating_points: int = 0
    # Total progress in percent
    progress: int = 0
    courses: list[ProfileCourse] = []


class ProfileChanges(Changes):
    # The None defaults only mean "not sent". The name itself can't be null.
    full_name: FullName = None
    department_id: RowId | None = None
    phone: Phone | None = None


class ChangePasswordRequest(BaseModel):
    current_password: Annotated[str, StringConstraints(max_length=128)]
    new_password: NewPassword


class SettingsOut(FromModel):
    # False until the user changes a setting for the first time
    is_saved: bool = True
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
