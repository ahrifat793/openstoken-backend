from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import FromModel
from app.schemas.jobs import JobOut
from app.schemas.profile import StudentSkillItem

TaskCategory = Literal["study", "job"]


class TaskOut(FromModel):
    id: int
    title: str
    description: str | None
    category: TaskCategory
    due_date: date | None
    # Empty while the task is not done
    completed_at: datetime | None


class FinishTask(BaseModel):
    # A finished task stays finished, because its points are already given
    is_completed: Literal[True]


class JobProgress(BaseModel):
    percent: int
    # The most complete resume of the student, from 0 to 100
    resume_percent: int
    has_job_score: bool
    has_mock_interview: bool


class Progress(BaseModel):
    percent: int
    is_profile_filled: bool
    total_tasks: int
    completed_tasks: int
    job_preparation: JobProgress


class Dashboard(BaseModel):
    progress: Progress
    rating_points: int
    skills: list[StudentSkillItem]
    upcoming_tasks: list[TaskOut]


class JobPreparation(BaseModel):
    progress: JobProgress
    # The newest score of any resume, empty until the first one
    job_score: float | None
    suggested_jobs: list[JobOut]
    upcoming_tasks: list[TaskOut]
