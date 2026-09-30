"""Stock-operation metadata; transaction and authorization rules live in future services."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index,
    String, UniqueConstraint, Uuid, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class InventoryOperation(Base):
    __tablename__ = "inventory_operations"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "id", name="uq_inventory_operations_restaurant_id_id"),
        UniqueConstraint(
            "restaurant_id", "idempotency_key",
            name="uq_inventory_operations_restaurant_idempotency",
        ),
        UniqueConstraint(
            "restaurant_id", "reverses_operation_id",
            name="uq_inventory_operations_restaurant_reversal",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "recorded_by_user_id"], ["users.restaurant_id", "users.id"],
            name="fk_inventory_operations_restaurant_user", ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "order_id"], ["orders.restaurant_id", "orders.id"],
            name="fk_inventory_operations_restaurant_order", ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "reverses_operation_id"],
            ["inventory_operations.restaurant_id", "inventory_operations.id"],
            name="fk_inventory_operations_restaurant_reversal", ondelete="RESTRICT",
        ),
        CheckConstraint(
            "kind IN ('opening', 'receipt', 'adjustment', 'waste', 'order_consumption', 'reversal')",
            name="ck_inventory_operations_kind",
        ),
        CheckConstraint(
            "request_fingerprint ~ '^[0-9a-f]{64}$'",
            name="ck_inventory_operations_fingerprint",
        ),
        CheckConstraint("reason ~ '[^[:space:]]'", name="ck_inventory_operations_reason"),
        CheckConstraint(
            "(kind = 'reversal' AND reverses_operation_id IS NOT NULL) OR "
            "(kind <> 'reversal' AND reverses_operation_id IS NULL)",
            name="ck_inventory_operations_reversal_reference",
        ),
        CheckConstraint(
            "reverses_operation_id IS NULL OR reverses_operation_id <> id",
            name="ck_inventory_operations_not_self_reversal",
        ),
        CheckConstraint(
            "(kind = 'order_consumption' AND order_id IS NOT NULL) OR "
            "kind = 'reversal' OR "
            "(kind NOT IN ('order_consumption', 'reversal') AND order_id IS NULL)",
            name="ck_inventory_operations_order_reference",
        ),
        Index(
            "uq_inventory_operations_order_consumption",
            "restaurant_id", "order_id", unique=True,
            postgresql_where=text("kind = 'order_consumption'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    idempotency_key: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    recorded_by_user_id: Mapped[int] = mapped_column(nullable=False)
    order_id: Mapped[int | None] = mapped_column(nullable=True)
    reverses_operation_id: Mapped[int | None] = mapped_column(nullable=True)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
