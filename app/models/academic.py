from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    desc,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, PrimaryKey, UpdatedAt

if TYPE_CHECKING:
    from app.models.task import Task


class StudentSemester(Base):
    __tablename__ = "student_semesters"
    __table_args__ = (
        UniqueConstraint("user_id", "semester_no", name="uq_student_semesters_user_no"),
        CheckConstraint("semester_no >= 1", name="ck_student_semesters_no"),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_student_semesters_user", ondelete="CASCADE")
    )
    semester_no: Mapped[int] = mapped_column(SmallInteger)
    name: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    courses: Mapped[list["StudentCourse"]] = relationship(
        back_populates="semester",
        order_by="StudentCourse.id",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class StudentCourse(Base):
    __tablename__ = "student_courses"
    __table_args__ = (
        UniqueConstraint("semester_id", "course_code", name="uq_student_courses_semester_code"),
        CheckConstraint("credit >= 0", name="ck_student_courses_credit"),
        CheckConstraint("marks BETWEEN 0 AND 100", name="ck_student_courses_marks"),
        CheckConstraint("grade_point BETWEEN 0 AND 4", name="ck_student_courses_grade"),
        CheckConstraint("attendance BETWEEN 0 AND 100", name="ck_student_courses_attendance"),
    )

    id: Mapped[PrimaryKey]
    semester_id: Mapped[int] = mapped_column(
        ForeignKey("student_semesters.id", name="fk_student_courses_semester", ondelete="CASCADE")
    )
    course_code: Mapped[str] = mapped_column(String(20))
    course_name: Mapped[str] = mapped_column(String(150))
    credit: Mapped[Decimal] = mapped_column(Numeric(3, 1))
    marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    grade_point: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    attendance: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    is_completed: Mapped[bool] = mapped_column(server_default="false")
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    semester: Mapped[StudentSemester] = relationship(back_populates="courses")


class StudyPlan(Base):
    __tablename__ = "study_plans"
    __table_args__ = (
        CheckConstraint("type IN ('study', 'improvement')", name="ck_study_plans_type"),
        Index("idx_plans_user_type_time", "user_id", "type", desc("created_at")),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_study_plans_user", ondelete="CASCADE")
    )
    type: Mapped[str] = mapped_column(String(20))
    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("student_courses.id", name="fk_study_plans_course", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[CreatedAt]

    course: Mapped[StudentCourse | None] = relationship()
    tasks: Mapped[list["Task"]] = relationship(
        order_by="[Task.due_date, Task.id]", passive_deletes=True
    )
