from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, PrimaryKey, UpdatedAt


class Menu(Base):
    __tablename__ = "menus"
    __table_args__ = (UniqueConstraint("slug", name="uq_menus_slug"),)

    id: Mapped[PrimaryKey]
    name: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(100))
    path: Mapped[str] = mapped_column(String(255))
    icon: Mapped[str | None] = mapped_column(String(50))
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0")
    is_active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class RoleMenu(Base):
    __tablename__ = "role_menus"
    __table_args__ = (
        UniqueConstraint("role", "menu_id", name="uq_role_menus_role_menu"),
        CheckConstraint("role IN ('student', 'admin')", name="ck_role_menus_role"),
    )

    id: Mapped[PrimaryKey]
    role: Mapped[str] = mapped_column(String(20))
    menu_id: Mapped[int] = mapped_column(
        ForeignKey("menus.id", name="fk_role_menus_menu", ondelete="CASCADE")
    )

    menu: Mapped[Menu] = relationship()


class UserMenu(Base):
    """A menu added to (is_allowed) or removed from one user, on top of the role default."""

    __tablename__ = "user_menus"
    __table_args__ = (UniqueConstraint("user_id", "menu_id", name="uq_user_menus_user_menu"),)

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_user_menus_user", ondelete="CASCADE")
    )
    menu_id: Mapped[int] = mapped_column(
        ForeignKey("menus.id", name="fk_user_menus_menu", ondelete="CASCADE")
    )
    is_allowed: Mapped[bool]
    created_at: Mapped[CreatedAt]

    menu: Mapped[Menu] = relationship()
