from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.common import FromModel, one_line


class NewInterview(BaseModel):
    target_role: one_line(100)


class NewAnswer(BaseModel):
    # Which question the student saw, so an answer never lands on another question
    question_no: Annotated[int, Field(ge=1, le=100)]
    answer: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)
    ]


class InterviewSummary(BaseModel):
    id: int
    target_role: str
    answered: int
    total_questions: int
    # Empty until all questions are answered
    total_score: float | None
    started_at: datetime
    completed_at: datetime | None


class InterviewQuestionOut(FromModel):
    question_no: int
    question: str
    answer: str | None
    score: float | None
    feedback: str | None


class InterviewOut(InterviewSummary):
    feedback: str | None
    questions: list[InterviewQuestionOut]
