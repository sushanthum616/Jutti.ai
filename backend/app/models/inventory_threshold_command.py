"""Threshold evidence mapping; authorization and execution belong to the service."""
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Integer, Numeric,
    String, UniqueConstraint, Uuid, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class InventoryThresholdCommand(Base):
    __tablename__ = "inventory_threshold_commands"
    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "idempotency_key",
            name="uq_threshold_commands_scope_key",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            "recorded_by_user_id",
            "requested_ingredient_id",
            name="uq_threshold_commands_scope_snapshot",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "recorded_by_user_id"],
            ["users.restaurant_id", "users.id"],
            name="fk_threshold_commands_scope_user",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "requested_ingredient_id > 0",
            name="ck_threshold_commands_ingredient_positive",
        ),
        CheckConstraint("version = 1", name="ck_threshold_commands_version"),
        CheckConstraint("kind IN ('initial_configuration', 'threshold_update')", name="ck_threshold_commands_kind"),
        CheckConstraint(
            "(kind = 'initial_configuration' AND expected_threshold_id IS NULL AND expected_revision IS NULL) OR (kind = 'threshold_update' AND expected_threshold_id IS NOT NULL AND expected_revision IS NOT NULL AND expected_threshold_id > 0 AND expected_revision > 0)",
            name="ck_threshold_commands_expected_policy",
        ),
        CheckConstraint(
            "request_fingerprint ~ '^[0-9a-f]{64}$'",
            name="ck_threshold_commands_fingerprint",
        ),
        CheckConstraint(
            "threshold_quantity >= 0 AND threshold_quantity < 100000000",
            name="ck_threshold_commands_quantity_range",
        ),
        CheckConstraint("unit ~ '[^[:space:]]'", name="ck_threshold_commands_unit"),
    )

    id: Mapped[int] = mapped_column(Integer(), primary_key=True, nullable=False)
    restaurant_id: Mapped[int] = mapped_column(
        Integer(),
        ForeignKey("restaurants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    recorded_by_user_id: Mapped[int] = mapped_column(Integer(), nullable=False)
    requested_ingredient_id: Mapped[int] = mapped_column(Integer(), nullable=False)
    idempotency_key: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer(), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    threshold_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(50), nullable=False)
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    expected_threshold_id: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    expected_revision: Mapped[int | None] = mapped_column(Integer(), nullable=True)
