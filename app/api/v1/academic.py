from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import CurrentStudent, SessionDep, get_student, needs_menu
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
from app.schemas.common import RowId
from app.services import academic as academic_service
from app.services import tasks as tasks_service

router = APIRouter(
    prefix="/academic",
    tags=["Academic performance"],
    dependencies=[Depends(get_student), needs_menu("academic")],
)


@router.get("/overview")
def get_overview(db: SessionDep, user: CurrentStudent) -> Overview:
    return academic_service.get_overview(db, user)


@router.get("/semesters")
def list_semesters(db: SessionDep, user: CurrentStudent) -> list[SemesterOut]:
    return academic_service.list_semesters(db, user)


@router.post("/semesters", status_code=status.HTTP_201_CREATED)
def create_semester(body: NewSemester, db: SessionDep, user: CurrentStudent) -> SemesterOut:
    return academic_service.create_semester(db, user, body)


@router.patch("/semesters/{semester_id}")
def update_semester(
    semester_id: RowId, body: SemesterChanges, db: SessionDep, user: CurrentStudent
) -> SemesterOut:
    return academic_service.update_semester(db, user, semester_id, body)


@router.post("/semesters/{semester_id}/courses", status_code=status.HTTP_201_CREATED)
def add_course(
    semester_id: RowId, body: NewCourse, db: SessionDep, user: CurrentStudent
) -> CourseOut:
    return academic_service.add_course(db, user, semester_id, body)


@router.patch("/courses/{course_id}")
def update_course(
    course_id: RowId, body: CourseChanges, db: SessionDep, user: CurrentStudent
) -> CourseOut:
    """Send `semester_id` to move the course to another semester."""
    return academic_service.update_course(db, user, course_id, body)


@router.get("/activities", response_model=list[ActivityOut])
def list_activities(
    db: SessionDep, user: CurrentStudent, limit: Annotated[int, Query(ge=1, le=50)] = 10
):
    """Newest first."""
    return tasks_service.list_activities(db, user.id, limit)
