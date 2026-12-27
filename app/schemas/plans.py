from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.common import FromModel, RowId, one_line
from app.schemas.dashboard import TaskOut


class NewStudyPlan(BaseModel):
    goal: one_line(500)
    days: Annotated[int, Field(ge=3, le=90)]


class NewImprovementPlan(BaseModel):
    course_id: RowId


class PlanCourse(FromModel):
    id: int
    course_code: str
    course_name: str


class PlanOut(FromModel):
    id: int
    title: str
    content: str
    # Only for an improvement plan
    course: PlanCourse | None
    tasks: list[TaskOut]
    created_at: datetime
