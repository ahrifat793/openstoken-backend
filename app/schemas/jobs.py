from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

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


# --- Resumes ---

ResumeText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=3000)]
ResumeLine = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]


class ResumeContent(BaseModel):
    """The sections of a resume made in the app. A resume is complete when none is empty."""

    model_config = ConfigDict(extra="forbid")

    name: ResumeLine = ""
    email: ResumeLine = ""
    phone: ResumeLine = ""
    summary: ResumeText = ""
    education: ResumeText = ""
    skills: ResumeText = ""
    projects: ResumeText = ""
    experience: ResumeText = ""

    def get_percent(self) -> int:
        sections = list(self.model_dump().values())
        return int(100 * sum(bool(text) for text in sections) / len(sections) + 0.5)


class NewResume(BaseModel):
    title: one_line(150) = "My resume"
    # Without content the resume starts with the name, email, phone and skills of the student
    content: ResumeContent | None = None


class ResumeChanges(Changes):
    # The None defaults only mean "not sent"
    title: one_line(150) = None
    # Only the sections that are sent change, so the form can save while the student types
    content: ResumeContent = None


class ResumeSummary(BaseModel):
    id: int
    title: str
    source: Literal["built", "uploaded"]
    percent: int
    is_completed: bool
    job_score: float | None
    updated_at: datetime


class ResumeOut(ResumeSummary):
    # Empty for an uploaded resume
    content: ResumeContent | None
    score_feedback: str | None
