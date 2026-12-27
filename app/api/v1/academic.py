from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, SessionDep, needs_menu
from app.schemas.academic import (
    ActivityOut,
    CourseChanges,
    CourseOut,
    NewCourse,
    NewSemester,
    Overview,
    SemesterChanges,
    SemesterOut,
)
from app.schemas.ai_jobs import AiJobOut
from app.schemas.common import Message, RowId
from app.schemas.plans import NewImprovementPlan, PlanOut
from app.services import academic as academic_service
from app.services import plans as plans_service
from app.services import tasks as tasks_service

router = APIRouter(
    prefix="/academic",
    tags=["Academic performance"],
    dependencies=[needs_menu("academic")],
)


plans_router = APIRouter(
    prefix="/ai/improvement-plans",
    tags=["Academic performance"],
    dependencies=[needs_menu("academic")],
)


@router.get("/overview")
def get_overview(db: SessionDep, user: CurrentUser) -> Overview:
    return academic_service.get_overview(db, user)


@router.get("/semesters")
def list_semesters(db: SessionDep, user: CurrentUser) -> list[SemesterOut]:
    return academic_service.list_semesters(db, user)


@router.post("/semesters", status_code=status.HTTP_201_CREATED)
def create_semester(body: NewSemester, db: SessionDep, user: CurrentUser) -> SemesterOut:
    return academic_service.create_semester(db, user, body)


@router.patch("/semesters/{semester_id}")
def update_semester(
    semester_id: RowId, body: SemesterChanges, db: SessionDep, user: CurrentUser
) -> SemesterOut:
    return academic_service.update_semester(db, user, semester_id, body)


@router.delete("/semesters/{semester_id}")
def delete_semester(semester_id: RowId, db: SessionDep, user: CurrentUser) -> Message:
    """Its courses are deleted too."""
    academic_service.delete_semester(db, user, semester_id)
    return Message(message="Semester deleted.")


@router.post("/semesters/{semester_id}/courses", status_code=status.HTTP_201_CREATED)
def add_course(
    semester_id: RowId, body: NewCourse, db: SessionDep, user: CurrentUser
) -> CourseOut:
    return academic_service.add_course(db, user, semester_id, body)


@router.patch("/courses/{course_id}")
def update_course(
    course_id: RowId, body: CourseChanges, db: SessionDep, user: CurrentUser
) -> CourseOut:
    """Send `semester_id` to move the course to another semester."""
    return academic_service.update_course(db, user, course_id, body)


@router.delete("/courses/{course_id}")
def delete_course(course_id: RowId, db: SessionDep, user: CurrentUser) -> Message:
    academic_service.delete_course(db, user, course_id)
    return Message(message="Course deleted.")


@router.get("/activities", response_model=list[ActivityOut])
def list_activities(
    db: SessionDep, user: CurrentUser, limit: Annotated[int, Query(ge=1, le=50)] = 10
):
    """Newest first."""
    return tasks_service.list_activities(db, user.id, limit)


@plans_router.post("", response_model=AiJobOut, status_code=status.HTTP_202_ACCEPTED)
def start_improvement_plan(body: NewImprovementPlan, db: SessionDep, user: CurrentUser):
    """Only for a course at risk. Follow it with `GET /ai/jobs/{job_id}`."""
    return plans_service.start_improvement_plan(db, user, body.course_id)


@plans_router.get("", response_model=list[PlanOut])
def list_improvement_plans(db: SessionDep, user: CurrentUser):
    """The newest plan first."""
    return plans_service.list_plans(db, user, "improvement")
