from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    desc,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt, PrimaryKey


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("category IN ('study', 'job')", name="ck_tasks_category"),
        Index("idx_tasks_user_category", "user_id", "category"),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_tasks_user", ondelete="CASCADE")
    )
    study_plan_id: Mapped[int | None] = mapped_column(
        ForeignKey("study_plans.id", name="fk_tasks_study_plan", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(20))
    due_date: Mapped[date | None]
    completed_at: Mapped[datetime | None]
    created_at: Mapped[CreatedAt]


class RatingPoint(Base):
    __tablename__ = "rating_points"
    __table_args__ = (
        # Stops the same work from earning points twice
        UniqueConstraint("user_id", "source_type", "source_id", name="uq_rating_points_user_source"),
        CheckConstraint(
            "source_type IN ('task', 'mock_interview', 'resume')",
            name="ck_rating_points_source_type",
        ),
        CheckConstraint("points > 0", name="ck_rating_points_points"),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_rating_points_user", ondelete="CASCADE")
    )
    source_type: Mapped[str] = mapped_column(String(30))
    # Id of a task, interview or resume depending on source_type, so there is no foreign key
    source_id: Mapped[int]
    points: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[CreatedAt]


class Activity(Base):
    __tablename__ = "activities"
    __table_args__ = (Index("idx_activities_user_time", "user_id", desc("created_at")),)

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_activities_user", ondelete="CASCADE")
    )
    type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(200))
    # Points to a different table depending on type, so there is no foreign key
    reference_id: Mapped[int | None]
    created_at: Mapped[CreatedAt]
