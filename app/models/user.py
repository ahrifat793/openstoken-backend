from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, PrimaryKey, UpdatedAt


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("name", name="uq_departments_name"),
        UniqueConstraint("short_name", name="uq_departments_short_name"),
    )

    id: Mapped[PrimaryKey]
    name: Mapped[str] = mapped_column(String(150))
    short_name: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[CreatedAt]


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        # Only @seu.edu.bd addresses, in lower case. "\:" is a plain colon for SQLAlchemy.
        CheckConstraint(
            r"email = lower(email) AND email ~ '^[^@[\:space\:]]+@seu[.]edu[.]bd$'",
            name="ck_users_email",
        ),
        CheckConstraint("role IN ('student', 'admin')", name="ck_users_role"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_users_status"),
    )

    id: Mapped[PrimaryKey]
    full_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(20))
    photo_url: Mapped[str | None] = mapped_column(String(500))
    department_id: Mapped[int | None] = mapped_column(
        ForeignKey("departments.id", name="fk_users_department", ondelete="SET NULL")
    )
    role: Mapped[str] = mapped_column(String(20), server_default="student")
    status: Mapped[str] = mapped_column(String(20), server_default="active")
    is_email_verified: Mapped[bool] = mapped_column(server_default="false")
    failed_login_count: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    locked_until: Mapped[datetime | None]
    password_changed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # The day of the last reminder email, so nobody gets two on one day
    last_reminder_on: Mapped[date | None]
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    department: Mapped[Department | None] = relationship()
    student_profile: Mapped["StudentProfile | None"] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    settings: Mapped["UserSettings | None"] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    student_skills: Mapped[list["StudentSkill"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )


class StudentProfile(Base):
    __tablename__ = "student_profiles"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_student_profiles_user"),
        CheckConstraint("current_year >= 1", name="ck_student_profiles_year"),
        CheckConstraint("current_semester >= 1", name="ck_student_profiles_semester"),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_student_profiles_user", ondelete="CASCADE")
    )
    current_year: Mapped[int | None] = mapped_column(SmallInteger)
    current_semester: Mapped[int | None] = mapped_column(SmallInteger)
    interests: Mapped[list[str]] = mapped_column(server_default="{}")
    career_goal: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class Skill(Base):
    __tablename__ = "skills"
    __table_args__ = (UniqueConstraint("name", name="uq_skills_name"),)

    id: Mapped[PrimaryKey]
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[CreatedAt]


class StudentSkill(Base):
    __tablename__ = "student_skills"
    __table_args__ = (
        UniqueConstraint("user_id", "skill_id", name="uq_student_skills_user_skill"),
        CheckConstraint(
            "level IN ('beginner', 'intermediate', 'advanced')", name="ck_student_skills_level"
        ),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_student_skills_user", ondelete="CASCADE")
    )
    skill_id: Mapped[int] = mapped_column(
        ForeignKey("skills.id", name="fk_student_skills_skill", ondelete="CASCADE")
    )
    level: Mapped[str] = mapped_column(String(20), server_default="beginner")
    created_at: Mapped[CreatedAt]

    skill: Mapped[Skill] = relationship()


class UserSettings(Base):
    __tablename__ = "user_settings"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_user_settings_user"),
        CheckConstraint("language IN ('en', 'bn')", name="ck_user_settings_language"),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_user_settings_user", ondelete="CASCADE")
    )
    dark_mode: Mapped[bool] = mapped_column(server_default="false")
    language: Mapped[str] = mapped_column(String(5), server_default="en")
    email_notification: Mapped[bool] = mapped_column(server_default="true")
    updated_at: Mapped[UpdatedAt]
