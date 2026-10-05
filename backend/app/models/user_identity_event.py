"""Identity persistence schema only.

This mapping does not enforce append-only evidence, canonical request hashing,
observed-state agreement, atomic writes, authorization, or timestamp updates.
Those guarantees belong to the future owned lifecycle service.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKeyConstraint,
    String, UniqueConstraint, Uuid, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class UserIdentityEvent(Base):
    __tablename__ = "user_identity_events"
    __table_args__ = (
        UniqueConstraint("command_ref", name="uq_user_identity_events_command"),
        ForeignKeyConstraint(
            ["link_id", "user_id", "issuer", "subject"],
            [
                "user_identity_links.id",
                "user_identity_links.user_id",
                "user_identity_links.issuer",
                "user_identity_links.subject",
            ],
            name="fk_user_identity_events_link_snapshot",
            ondelete="RESTRICT",
            onupdate="RESTRICT",
        ),
        CheckConstraint(
            "length(issuer) > 0 AND issuer !~ '[[:space:]]'",
            name="ck_user_identity_events_issuer",
        ),
        CheckConstraint(
            "length(subject) > 0 AND subject !~ '[[:space:]]'",
            name="ck_user_identity_events_subject",
        ),
        CheckConstraint(
            "action IN ('create', 'activate', 'disable', 'offboard')",
            name="ck_user_identity_events_action",
        ),
        CheckConstraint(
            "outcome IN ('applied', 'no_change')",
            name="ck_user_identity_events_outcome",
        ),
        CheckConstraint("resulting_version > 0", name="ck_user_identity_events_resulting_version"),
        CheckConstraint(
            "resulting_state IN ('active', 'disabled')",
            name="ck_user_identity_events_resulting_state",
        ),
        CheckConstraint("operator_ref ~ '[^[:space:]]'", name="ck_user_identity_events_operator"),
        CheckConstraint("approval_ref ~ '[^[:space:]]'", name="ck_user_identity_events_approval"),
        CheckConstraint("reason ~ '[^[:space:]]'", name="ck_user_identity_events_reason"),
        CheckConstraint(
            "request_fingerprint ~ '^[0-9a-f]{64}$'",
            name="ck_user_identity_events_fingerprint",
        ),
        CheckConstraint(
            "(action = 'create' AND expected_version IS NULL AND outcome = 'applied' AND "
            "previous_version IS NULL AND previous_state IS NULL AND resulting_version = 1 AND "
            "resulting_state = 'disabled' AND resulting_user_is_active = "
            "previous_user_is_active) OR (action = 'create' AND expected_version IS NULL AND "
            "outcome = 'no_change' AND previous_version IS NOT NULL AND previous_version > 0 "
            "AND previous_state IS NOT NULL AND previous_state IN ('active', 'disabled') AND "
            "resulting_version = previous_version AND resulting_state = previous_state AND "
            "resulting_user_is_active = previous_user_is_active) OR (action IN ('activate', "
            "'disable', 'offboard') AND expected_version IS NOT NULL AND expected_version > 0 "
            "AND previous_version IS NOT NULL AND previous_version > 0 AND previous_state IS "
            "NOT NULL AND previous_state IN ('active', 'disabled') AND expected_version = "
            "previous_version AND ((outcome = 'applied' AND resulting_version = "
            "previous_version + 1 AND ((action = 'activate' AND previous_state = 'disabled' "
            "AND resulting_state = 'active' AND previous_user_is_active = true AND "
            "resulting_user_is_active = true) OR (action = 'disable' AND previous_state = "
            "'active' AND resulting_state = 'disabled' AND resulting_user_is_active = "
            "previous_user_is_active) OR (action = 'offboard' AND resulting_state = 'disabled' "
            "AND resulting_user_is_active = false AND (previous_state = 'active' OR "
            "previous_user_is_active = true)))) OR (outcome = 'no_change' AND "
            "resulting_version = previous_version AND resulting_state = previous_state AND "
            "resulting_user_is_active = previous_user_is_active AND ((action = 'activate' AND "
            "resulting_state = 'active' AND resulting_user_is_active = true) OR (action = "
            "'disable' AND resulting_state = 'disabled') OR (action = 'offboard' AND "
            "resulting_state = 'disabled' AND resulting_user_is_active = false)))))",
            name="ck_user_identity_events_lifecycle",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    link_id: Mapped[int] = mapped_column(nullable=False)
    user_id: Mapped[int] = mapped_column(nullable=False)
    issuer: Mapped[str] = mapped_column(String(512, collation="C"), nullable=False)
    subject: Mapped[str] = mapped_column(String(128, collation="C"), nullable=False)
    command_ref: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    expected_version: Mapped[int | None] = mapped_column(nullable=True)
    previous_version: Mapped[int | None] = mapped_column(nullable=True)
    resulting_version: Mapped[int] = mapped_column(nullable=False)
    previous_state: Mapped[str | None] = mapped_column(String(16), nullable=True)
    resulting_state: Mapped[str] = mapped_column(String(16), nullable=False)
    previous_user_is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    resulting_user_is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    operator_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    approval_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        nullable=False,
    )
