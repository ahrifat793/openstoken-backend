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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, PrimaryKey, UpdatedAt


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    __table_args__ = (Index("idx_chats_user_time", "user_id", desc("updated_at")),)

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_chat_sessions_user", ondelete="CASCADE")
    )
    title: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    messages: Mapped[list["ChatMessage"]] = relationship(
        order_by="ChatMessage.id", cascade="all, delete-orphan", passive_deletes=True
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("sender IN ('user', 'ai')", name="ck_chat_messages_sender"),
        Index("idx_messages_session", "session_id", "id"),
    )

    id: Mapped[PrimaryKey]
    session_id: Mapped[int] = mapped_column(
        ForeignKey("chat_sessions.id", name="fk_chat_messages_session", ondelete="CASCADE")
    )
    sender: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


class PopularQuestion(Base):
    __tablename__ = "popular_questions"
    __table_args__ = (UniqueConstraint("question", name="uq_popular_questions_question"),)

    id: Mapped[PrimaryKey]
    question: Mapped[str] = mapped_column(String(255))
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0")
    is_active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[CreatedAt]
