import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    desc,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt, PrimaryKey


class OtpCode(Base):
    __tablename__ = "otp_codes"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('email_verification', 'password_reset')", name="ck_otp_codes_purpose"
        ),
        Index("idx_otp_user_purpose", "user_id", "purpose", desc("created_at")),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_otp_codes_user", ondelete="CASCADE")
    )
    code_hash: Mapped[str] = mapped_column(String(255))
    purpose: Mapped[str] = mapped_column(String(30))
    attempt_count: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    created_at: Mapped[CreatedAt]


class BlacklistedToken(Base):
    __tablename__ = "token_blacklist"
    __table_args__ = (
        UniqueConstraint("jti", name="uq_token_blacklist_jti"),
        CheckConstraint("token_type IN ('access', 'refresh')", name="ck_token_blacklist_type"),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", name="fk_token_blacklist_user", ondelete="CASCADE")
    )
    jti: Mapped[uuid.UUID]
    token_type: Mapped[str] = mapped_column(String(10))
    expires_at: Mapped[datetime]
    created_at: Mapped[CreatedAt]
