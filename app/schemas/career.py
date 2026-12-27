from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.schemas.common import FromModel, ShortText, one_line
from app.schemas.profile import remove_repeats


def short_list(max_length: int) -> type[list[str]]:
    return Annotated[
        list[ShortText],
        Field(min_length=1, max_length=max_length),
        AfterValidator(remove_repeats),
    ]


class NewCareerAnalysis(BaseModel):
    academic_level: one_line(50)
    interests: short_list(20)
    favorite_subjects: short_list(20)
    skills: short_list(30)
    # Empty when the student is not sure
    career_goal: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, max_length=255),
            AfterValidator(lambda text: text or None),
        ]
        | None
    ) = None


class CareerSummary(BaseModel):
    id: int
    top_career: str
    # Out of 100, for the first career
    total_score: float
    created_at: datetime


class CareerOut(FromModel):
    rank: int
    career_name: str


class CareerAnalysisOut(FromModel):
    id: int
    academic_level: str
    interests: list[str]
    favorite_subjects: list[str]
    skills: list[str]
    career_goal: str | None
    total_score: float
    # The summary, then for each career why it fits and what to learn
    analysis: str
    careers: list[CareerOut] = Field(validation_alias="recommendations")
    created_at: datetime
