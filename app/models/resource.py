from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, PrimaryKey, UpdatedAt


class ResourceCategory(Base):
    __tablename__ = "resource_categories"
    __table_args__ = (UniqueConstraint("name", name="uq_resource_categories_name"),)

    id: Mapped[PrimaryKey]
    name: Mapped[str] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0")
    created_at: Mapped[CreatedAt]


class LearningResource(Base):
    __tablename__ = "learning_resources"

    id: Mapped[PrimaryKey]
    category_id: Mapped[int] = mapped_column(
        ForeignKey(
            "resource_categories.id", name="fk_learning_resources_category", ondelete="RESTRICT"
        )
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(1000))
    source_name: Mapped[str | None] = mapped_column(String(100))
    is_featured: Mapped[bool] = mapped_column(server_default="false")
    is_free: Mapped[bool] = mapped_column(server_default="false")
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    category: Mapped[ResourceCategory] = relationship()


class SocialLink(Base):
    __tablename__ = "social_links"
    __table_args__ = (UniqueConstraint("platform", name="uq_social_links_platform"),)

    id: Mapped[PrimaryKey]
    platform: Mapped[str] = mapped_column(String(50))
    url: Mapped[str] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0")
    is_active: Mapped[bool] = mapped_column(server_default="true")
