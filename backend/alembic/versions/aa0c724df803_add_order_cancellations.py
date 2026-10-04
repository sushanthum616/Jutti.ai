"""Add dedicated open-order cancellation evidence.

Revision ID: aa0c724df803
Revises: 0278b1d6bd85

Schema only: no order updates, cancellation backfill or inventory changes.
Downgrade discards cancellation evidence and requires a retention decision.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "aa0c724df803"
down_revision: Union[str, Sequence[str], None] = "0278b1d6bd85"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "order_cancellations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("restaurant_id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("cancelled_by_user_id", sa.Integer(), nullable=False),
        sa.Column(
            "cancelled_at", sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"), nullable=False,
        ),
        sa.Column("cancellation_reason", sa.String(length=500), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.CheckConstraint(
            "cancellation_reason ~ '[^[:space:]]'", name="ck_order_cancellations_reason",
        ),
        sa.CheckConstraint(
            "request_fingerprint ~ '^[0-9a-f]{64}$'",
            name="ck_order_cancellations_fingerprint",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "order_id"], ["orders.restaurant_id", "orders.id"],
            name="fk_order_cancellations_restaurant_order", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "cancelled_by_user_id"], ["users.restaurant_id", "users.id"],
            name="fk_order_cancellations_restaurant_user", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "restaurant_id", "order_id", name="uq_order_cancellations_restaurant_order",
        ),
        sa.UniqueConstraint(
            "restaurant_id", "idempotency_key",
            name="uq_order_cancellations_restaurant_idempotency",
        ),
    )


def downgrade() -> None:
    op.drop_table("order_cancellations")
