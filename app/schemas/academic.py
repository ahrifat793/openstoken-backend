from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from app.schemas.common import Changes, FromModel, RowId, one_line

SemesterNo = Annotated[int, Field(ge=1, le=12)]
# "cse 101" and "CSE101" are the same course
CourseCode = Annotated[one_line(20), AfterValidator(lambda code: code.replace(" ", "").upper())]
Credit = Annotated[Decimal, Field(ge=0, le=20, decimal_places=1)]
Percent = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]


# --- What the student sends ---


class NewSemester(BaseModel):
    semester_no: SemesterNo
    # Without a name it is called "Semester 3"
    name: one_line(50) | None = None


class SemesterChanges(Changes):
    # The None defaults only mean "not sent"
    semester_no: SemesterNo = None
    name: one_line(50) = None


class NewCourse(BaseModel):
    course_code: CourseCode
    course_name: one_line(150)
    credit: Credit
    # Empty while the result is not out yet. The grade is worked out from the marks.
    marks: Percent | None = None
    attendance: Percent | None = None


class CourseChanges(Changes):
    # Sending null for marks or attendance removes them. The other None defaults mean "not sent".
    semester_id: RowId = None
    course_code: CourseCode = None
    course_name: one_line(150) = None
    credit: Credit = None
    marks: Percent | None = None
    attendance: Percent | None = None


# --- What the student gets ---


class CourseOut(FromModel):
    id: int
    semester_id: int
    course_code: str
    course_name: str
    credit: float
    marks: float | None
    grade: str | None
    grade_point: float | None
    attendance: float | None
    is_completed: bool


class SemesterOut(FromModel):
    id: int
    semester_no: int
    name: str
    courses: list[CourseOut]


class SemesterResult(BaseModel):
    """One point of the graph."""

    semester_no: int
    name: str
    gpa: float
    # The CGPA up to and including this semester
    cgpa: float


class OverviewCourse(BaseModel):
    id: int
    course_code: str
    course_name: str
    semester_no: int
    marks: float | None
    attendance: float | None


class AtRiskCourse(OverviewCourse):
    reasons: list[str]


class Overview(BaseModel):
    # Empty until there is a first result
    cgpa: float | None
    attendance: float | None
    total_courses: int
    completed_courses: int
    semesters: list[SemesterResult]
    at_risk: list[AtRiskCourse]
    best_semester: SemesterResult | None
    perfect_attendance: list[OverviewCourse]


class ActivityOut(FromModel):
    id: int
    type: str
    title: str
    created_at: datetime
