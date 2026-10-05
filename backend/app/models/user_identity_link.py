"""Identity persistence schema only.

This mapping does not enforce append-only evidence, canonical request hashing,
observed-state agreement, atomic writes, authorization, or timestamp updates.
Those guarantees belong to the future owned lifecycle service.
"""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class UserIdentityLink(Base):
    __tablename__ = "user_identity_links"
    __table_args__ = (
        UniqueConstraint("issuer", "subject", name="uq_user_identity_links_identity"),
        UniqueConstraint("user_id", name="uq_user_identity_links_user"),
        UniqueConstraint(
            "id",
            "user_id",
            "issuer",
            "subject",
            name="uq_user_identity_links_snapshot",
        ),
        CheckConstraint(
            "length(issuer) > 0 AND issuer !~ '[[:space:]]'",
            name="ck_user_identity_links_issuer",
        ),
        CheckConstraint(
            "length(subject) > 0 AND subject !~ '[[:space:]]'",
            name="ck_user_identity_links_subject",
        ),
        CheckConstraint("state IN ('active', 'disabled')", name="ck_user_identity_links_state"),
        CheckConstraint("lifecycle_version > 0", name="ck_user_identity_links_version"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    issuer: Mapped[str] = mapped_column(String(512, collation="C"), nullable=False)
    subject: Mapped[str] = mapped_column(String(128, collation="C"), nullable=False)
    state: Mapped[str] = mapped_column(
        String(16),
        server_default=text("'disabled'"),
        nullable=False,
    )
    lifecycle_version: Mapped[int] = mapped_column(server_default=text("1"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        nullable=False,
    )
