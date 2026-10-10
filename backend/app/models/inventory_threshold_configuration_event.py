"""Threshold evidence mapping; authorization and execution belong to the service."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Integer, Numeric,
    String, UniqueConstraint, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class InventoryThresholdConfigurationEvent(Base):
    __tablename__ = "inventory_threshold_configuration_events"
    __table_args__ = (
        UniqueConstraint("command_id", name="uq_threshold_events_command"),
        ForeignKeyConstraint(
            ["restaurant_id", "command_id", "recorded_by_user_id", "ingredient_id"],
            [
                "inventory_threshold_commands.restaurant_id",
                "inventory_threshold_commands.id",
                "inventory_threshold_commands.recorded_by_user_id",
                "inventory_threshold_commands.requested_ingredient_id",
            ],
            name="fk_threshold_events_command_snapshot",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id", "threshold_id"],
            [
                "inventory_thresholds.restaurant_id",
                "inventory_thresholds.ingredient_id",
                "inventory_thresholds.id",
            ],
            name="fk_threshold_events_scope_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            name="fk_threshold_events_scope_ingredient",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "recorded_by_user_id"],
            ["users.restaurant_id", "users.id"],
            name="fk_threshold_events_scope_user",
            ondelete="RESTRICT",
        ),
        CheckConstraint("outcome IN ('created', 'unchanged', 'updated')", name="ck_threshold_events_outcome"),
        CheckConstraint(
            "new_quantity >= 0 AND new_quantity < 100000000",
            name="ck_threshold_events_new_quantity_range",
        ),
        CheckConstraint(
            "previous_quantity IS NULL OR (previous_quantity >= 0 AND previous_quantity < "
            "100000000)",
            name="ck_threshold_events_previous_quantity_range",
        ),
        CheckConstraint("new_unit ~ '[^[:space:]]'", name="ck_threshold_events_new_unit"),
        CheckConstraint(
            "previous_unit IS NULL OR previous_unit ~ '[^[:space:]]'",
            name="ck_threshold_events_previous_unit",
        ),
        CheckConstraint(
            "(evidence_version = 1 AND previous_revision IS NULL AND new_revision IS NULL AND ((outcome = 'created' AND previous_quantity IS NULL AND previous_unit IS NULL) OR (outcome = 'unchanged' AND previous_quantity IS NOT NULL AND previous_unit IS NOT NULL AND previous_quantity = new_quantity AND previous_unit = new_unit))) OR (evidence_version = 2 AND ((outcome = 'created' AND previous_quantity IS NULL AND previous_unit IS NULL AND previous_revision IS NULL AND new_revision IS NOT NULL AND new_revision = 1) OR (outcome = 'unchanged' AND previous_quantity IS NOT NULL AND previous_unit IS NOT NULL AND previous_revision IS NOT NULL AND new_revision IS NOT NULL AND previous_revision > 0 AND new_revision = previous_revision AND previous_quantity = new_quantity AND previous_unit = new_unit) OR (outcome = 'updated' AND previous_quantity IS NOT NULL AND previous_unit IS NOT NULL AND previous_revision IS NOT NULL AND new_revision IS NOT NULL AND previous_revision > 0 AND new_revision::bigint = previous_revision::bigint + 1 AND previous_quantity <> new_quantity AND previous_unit = new_unit)))",
            name="ck_threshold_events_snapshot_outcome",
        ),
    )

    id: Mapped[int] = mapped_column(Integer(), primary_key=True, nullable=False)
    restaurant_id: Mapped[int] = mapped_column(
        Integer(),
        ForeignKey("restaurants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    command_id: Mapped[int] = mapped_column(Integer(), nullable=False)
    recorded_by_user_id: Mapped[int] = mapped_column(Integer(), nullable=False)
    ingredient_id: Mapped[int] = mapped_column(Integer(), nullable=False)
    threshold_id: Mapped[int] = mapped_column(Integer(), nullable=False)
    previous_quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    previous_unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    new_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    new_unit: Mapped[str] = mapped_column(String(50), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    configured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    evidence_version: Mapped[int] = mapped_column(Integer(), nullable=False, server_default=text("2"))
    previous_revision: Mapped[int | None] = mapped_column(Integer(), nullable=True)
    new_revision: Mapped[int | None] = mapped_column(Integer(), nullable=True)
