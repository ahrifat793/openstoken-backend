from decimal import Decimal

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

from app.models.base import Base, CreatedAt, PrimaryKey


class CareerAnalysis(Base):
    __tablename__ = "career_analyses"
    __table_args__ = (
        CheckConstraint("total_score BETWEEN 0 AND 100", name="ck_career_analyses_score"),
        Index("idx_career_user_time", "user_id", desc("created_at")),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_career_analyses_user", ondelete="CASCADE")
    )
    academic_level: Mapped[str] = mapped_column(String(50))
    interests: Mapped[list[str]] = mapped_column(server_default="{}")
    favorite_subjects: Mapped[list[str]] = mapped_column(server_default="{}")
    skills: Mapped[list[str]] = mapped_column(server_default="{}")
    career_goal: Mapped[str | None] = mapped_column(String(255))
    total_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    analysis: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]

    recommendations: Mapped[list["CareerRecommendation"]] = relationship(
        order_by="CareerRecommendation.rank", cascade="all, delete-orphan", passive_deletes=True
    )


class CareerRecommendation(Base):
    __tablename__ = "career_recommendations"
    __table_args__ = (
        UniqueConstraint("analysis_id", "rank", name="uq_career_recommendations_analysis_rank"),
        CheckConstraint("rank >= 1", name="ck_career_recommendations_rank"),
    )

    id: Mapped[PrimaryKey]
    analysis_id: Mapped[int] = mapped_column(
        ForeignKey(
            "career_analyses.id", name="fk_career_recommendations_analysis", ondelete="CASCADE"
        )
    )
    career_name: Mapped[str] = mapped_column(String(100))
    rank: Mapped[int] = mapped_column(SmallInteger)
