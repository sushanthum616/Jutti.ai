"""Cancellation evidence mapping only.

This does not enforce immutability, authorize retries, cancel orders or guarantee
status/evidence agreement. Those rules belong to the owned lifecycle service.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    String, UniqueConstraint, Uuid, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class OrderCancellation(Base):
    __tablename__ = "order_cancellations"
    __table_args__ = (
        UniqueConstraint(
            "restaurant_id", "order_id", name="uq_order_cancellations_restaurant_order",
        ),
        UniqueConstraint(
            "restaurant_id", "idempotency_key",
            name="uq_order_cancellations_restaurant_idempotency",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "order_id"], ["orders.restaurant_id", "orders.id"],
            name="fk_order_cancellations_restaurant_order", ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "cancelled_by_user_id"], ["users.restaurant_id", "users.id"],
            name="fk_order_cancellations_restaurant_user", ondelete="RESTRICT",
        ),
        CheckConstraint(
            "cancellation_reason ~ '[^[:space:]]'", name="ck_order_cancellations_reason",
        ),
        CheckConstraint(
            "request_fingerprint ~ '^[0-9a-f]{64}$'",
            name="ck_order_cancellations_fingerprint",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False,
    )
    order_id: Mapped[int] = mapped_column(nullable=False)
    cancelled_by_user_id: Mapped[int] = mapped_column(nullable=False)
    cancelled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp(), nullable=False,
    )
    cancellation_reason: Mapped[str] = mapped_column(String(500), nullable=False)
    idempotency_key: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
