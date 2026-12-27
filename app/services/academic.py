from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import StudentCourse, StudentSemester, User
from app.schemas.academic import (
    AtRiskCourse,
    CourseChanges,
    CourseOut,
    NewCourse,
    NewSemester,
    Overview,
    OverviewCourse,
    SemesterChanges,
    SemesterOut,
    SemesterResult,
)
from app.services.tasks import add_activity, delete_activities

# The lowest marks of each grade, from the highest grade down
GRADES = [
    (80, "A+", Decimal("4.00")),
    (75, "A", Decimal("3.75")),
    (70, "A-", Decimal("3.50")),
    (65, "B+", Decimal("3.25")),
    (60, "B", Decimal("3.00")),
    (55, "B-", Decimal("2.75")),
    (50, "C+", Decimal("2.50")),
    (45, "C", Decimal("2.25")),
    (40, "D", Decimal("2.00")),
    (0, "F", Decimal("0.00")),
]
# A course below one of these is at risk
RISK_MARKS = 50
RISK_ATTENDANCE = 70

RESULT_ACTIVITY = "semester_result"


# --- Calculations ---


def get_grade(marks: Decimal) -> tuple[str, Decimal]:
    return next((letter, point) for lowest, letter, point in GRADES if marks >= lowest)


def get_gpa(courses: Iterable[StudentCourse]) -> float | None:
    """The average grade point by credit. Courses without a result do not count."""
    finished = [course for course in courses if course.is_completed]
    credits = sum(course.credit for course in finished)
    if not credits:
        return None
    return rounded(sum(course.grade_point * course.credit for course in finished) / credits, "0.01")


def rounded(value: Decimal, step: str) -> float:
    return float(value.quantize(Decimal(step), ROUND_HALF_UP))


def get_risk_reasons(course: StudentCourse) -> list[str]:
    reasons = []
    if course.marks is not None and course.marks < RISK_MARKS:
        reasons.append(f"Marks are low ({float(course.marks):g}%)")
    if course.attendance is not None and course.attendance < RISK_ATTENDANCE:
        reasons.append(f"Attendance is low ({float(course.attendance):g}%)")
    return reasons


def get_overview(db: Session, user: User) -> Overview:
    semesters = load_semesters(db, user)
    courses = [course for semester in semesters for course in semester.courses]
    attendance = [course.attendance for course in courses if course.attendance is not None]

    results = []
    so_far: list[StudentCourse] = []
    for semester in semesters:
        so_far += semester.courses
        gpa = get_gpa(semester.courses)
        if gpa is not None:
            results.append(
                SemesterResult(
                    semester_no=semester.semester_no,
                    name=semester.name,
                    gpa=gpa,
                    cgpa=get_gpa(so_far),
                )
            )
    return Overview(
        cgpa=get_gpa(courses),
        attendance=rounded(sum(attendance) / len(attendance), "0.1") if attendance else None,
        total_courses=len(courses),
        completed_courses=sum(course.is_completed for course in courses),
        semesters=results,
        at_risk=[
            AtRiskCourse(**course_details(course), reasons=reasons)
            for course in courses
            if (reasons := get_risk_reasons(course))
        ],
        best_semester=max(results, key=lambda result: result.gpa, default=None),
        perfect_attendance=[
            OverviewCourse(**course_details(course))
            for course in courses
            if course.attendance == 100
        ],
    )


def course_details(course: StudentCourse) -> dict:
    return {
        "id": course.id,
        "course_code": course.course_code,
        "course_name": course.course_name,
        "semester_no": course.semester.semester_no,
        "marks": course.marks,
        "attendance": course.attendance,
    }


# --- Semesters ---


def load_semesters(db: Session, user: User) -> list[StudentSemester]:
    query = select(StudentSemester).where(StudentSemester.user_id == user.id)
    query = query.options(selectinload(StudentSemester.courses))
    return list(db.scalars(query.order_by(StudentSemester.semester_no)))


def list_semesters(db: Session, user: User) -> list[SemesterOut]:
    return [semester_output(semester) for semester in load_semesters(db, user)]


def semester_output(semester: StudentSemester) -> SemesterOut:
    return SemesterOut(
        id=semester.id,
        semester_no=semester.semester_no,
        name=semester.name,
        courses=[course_output(course) for course in semester.courses],
    )


def create_semester(db: Session, user: User, data: NewSemester) -> SemesterOut:
    semester = StudentSemester(
        user_id=user.id,
        semester_no=data.semester_no,
        name=data.name or default_name(data.semester_no),
    )
    db.add(semester)
    save(db, "You already added this semester.")
    return semester_output(semester)


def update_semester(
    db: Session, user: User, semester_id: int, changes: SemesterChanges
) -> SemesterOut:
    semester = get_semester(db, user, semester_id)
    if changes.semester_no and semester.name == default_name(semester.semester_no):
        semester.name = default_name(changes.semester_no)
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(semester, field, value)
    save(db, "You already added this semester.")
    return semester_output(semester)


def delete_semester(db: Session, user: User, semester_id: int) -> None:
    semester = get_semester(db, user, semester_id)
    delete_activities(db, user.id, RESULT_ACTIVITY, [course.id for course in semester.courses])
    db.delete(semester)
    db.commit()


def default_name(semester_no: int) -> str:
    return f"Semester {semester_no}"


def get_semester(db: Session, user: User, semester_id: int) -> StudentSemester:
    semester = db.get(StudentSemester, semester_id)
    if semester is None or semester.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This semester does not exist.")
    return semester


# --- Courses ---


def course_output(course: StudentCourse) -> CourseOut:
    return CourseOut(
        id=course.id,
        semester_id=course.semester_id,
        course_code=course.course_code,
        course_name=course.course_name,
        credit=course.credit,
        marks=course.marks,
        grade=get_grade(course.marks)[0] if course.marks is not None else None,
        grade_point=course.grade_point,
        attendance=course.attendance,
        is_completed=course.is_completed,
    )


def add_course(db: Session, user: User, semester_id: int, data: NewCourse) -> CourseOut:
    semester = get_semester(db, user, semester_id)
    course = StudentCourse(semester_id=semester.id, **data.model_dump())
    set_result(course)
    db.add(course)
    return save_course(db, user, course, "Added" if course.is_completed else None)


def update_course(db: Session, user: User, course_id: int, changes: CourseChanges) -> CourseOut:
    course = get_course(db, user, course_id)
    if changes.semester_id:
        get_semester(db, user, changes.semester_id)
    old_marks = course.marks
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(course, field, value)
    set_result(course)
    new_result = course.is_completed and course.marks != old_marks
    verb = "Added" if old_marks is None else "Updated"
    return save_course(db, user, course, verb if new_result else None)


def delete_course(db: Session, user: User, course_id: int) -> None:
    course = get_course(db, user, course_id)
    delete_activities(db, user.id, RESULT_ACTIVITY, [course.id])
    db.delete(course)
    db.commit()


def set_result(course: StudentCourse) -> None:
    """A course is finished as soon as it has marks, and the grade always follows the marks."""
    course.is_completed = course.marks is not None
    course.grade_point = get_grade(course.marks)[1] if course.is_completed else None


def save_course(db: Session, user: User, course: StudentCourse, verb: str | None) -> CourseOut:
    message = "This course is already in that semester."
    if verb:
        # The new course needs its id first
        save(db, message, commit=False)
        add_activity(
            db,
            user.id,
            activity_type=RESULT_ACTIVITY,
            title=f"{verb} {course.course_name} result",
            reference_id=course.id,
        )
    save(db, message)
    return course_output(course)


def get_course(db: Session, user: User, course_id: int) -> StudentCourse:
    course = db.get(StudentCourse, course_id)
    if course is None or course.semester.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This course does not exist.")
    return course


def save(db: Session, already_exists: str, *, commit: bool = True) -> None:
    try:
        if commit:
            db.commit()
        else:
            db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, already_exists) from None
