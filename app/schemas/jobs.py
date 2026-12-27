from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import Changes, Description, FromModel, Link, one_line

JobType = Literal["job", "internship"]


class JobOut(FromModel):
    id: int
    title: str
    company: str
    type: JobType
    description: str | None
    apply_url: str
    deadline: date
    # The last day itself still counts as open
    is_open: bool
    # Only for students: the job matches their skills or career goal
    suits_you: bool


class NewJob(BaseModel):
    title: one_line(150)
    company: one_line(150)
    type: JobType
    description: Description | None = None
    apply_url: Link
    deadline: date


class JobChanges(Changes):
    # The None defaults only mean "not sent"
    title: one_line(150) = None
    company: one_line(150) = None
    type: JobType = None
    description: Description | None = None
    apply_url: Link = None
    deadline: date = None
