from datetime import date, datetime
from decimal import Decimal
from typing import Any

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
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, PrimaryKey, UpdatedAt


class Resume(Base):
    __tablename__ = "resumes"
    __table_args__ = (
        CheckConstraint("source IN ('built', 'uploaded')", name="ck_resumes_source"),
        Index("idx_resumes_user_time", "user_id", desc("updated_at")),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_resumes_user", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(String(150))
    source: Mapped[str] = mapped_column(String(20))
    content: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    file_url: Mapped[str | None] = mapped_column(String(500))
    is_completed: Mapped[bool] = mapped_column(server_default="false")
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    scores: Mapped[list["ResumeScore"]] = relationship(
        order_by="[ResumeScore.created_at.desc(), ResumeScore.id.desc()]",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ResumeScore(Base):
    __tablename__ = "resume_scores"
    __table_args__ = (
        CheckConstraint("score BETWEEN 0 AND 100", name="ck_resume_scores_score"),
        Index("idx_scores_resume_time", "resume_id", desc("created_at")),
    )

    id: Mapped[PrimaryKey]
    resume_id: Mapped[int] = mapped_column(
        ForeignKey("resumes.id", name="fk_resume_scores_resume", ondelete="CASCADE")
    )
    score: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    feedback: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (CheckConstraint("type IN ('job', 'internship')", name="ck_jobs_type"),)

    id: Mapped[PrimaryKey]
    title: Mapped[str] = mapped_column(String(150))
    company: Mapped[str] = mapped_column(String(150))
    type: Mapped[str] = mapped_column(String(20))
    description: Mapped[str | None] = mapped_column(Text)
    apply_url: Mapped[str] = mapped_column(String(1000))
    deadline: Mapped[date]
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_jobs_created_by", ondelete="SET NULL")
    )
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class InterviewSession(Base):
    __tablename__ = "interview_sessions"
    __table_args__ = (
        CheckConstraint("total_score BETWEEN 0 AND 100", name="ck_interview_sessions_score"),
        Index("idx_interviews_user_time", "user_id", desc("started_at")),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_interview_sessions_user", ondelete="CASCADE")
    )
    target_role: Mapped[str] = mapped_column(String(100))
    total_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    feedback: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None]

    answers: Mapped[list["InterviewAnswer"]] = relationship(
        order_by="InterviewAnswer.question_no", cascade="all, delete-orphan", passive_deletes=True
    )


class InterviewAnswer(Base):
    __tablename__ = "interview_answers"
    __table_args__ = (
        UniqueConstraint("session_id", "question_no", name="uq_interview_answers_session_no"),
        CheckConstraint("question_no >= 1", name="ck_interview_answers_no"),
        CheckConstraint("score BETWEEN 0 AND 100", name="ck_interview_answers_score"),
    )

    id: Mapped[PrimaryKey]
    session_id: Mapped[int] = mapped_column(
        ForeignKey("interview_sessions.id", name="fk_interview_answers_session", ondelete="CASCADE")
    )
    question_no: Mapped[int] = mapped_column(SmallInteger)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    feedback: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]
