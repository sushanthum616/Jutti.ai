"""Add explicit ingredient threshold configuration.

Revision ID: 66026180a7bf
Revises: b73e96a4812f

No existing-table changes or backfill: absent rows remain unconfigured. Downgrade
ONLY drops this table and discards all configured thresholds; exercise the cycle
only in explicitly authorized isolated scratch testing.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "66026180a7bf"
down_revision: Union[str, Sequence[str], None] = "b73e96a4812f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "inventory_thresholds",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("restaurant_id", sa.Integer(), nullable=False),
        sa.Column("ingredient_id", sa.Integer(), nullable=False),
        sa.Column("threshold_quantity", sa.Numeric(12, 4), nullable=False),
        sa.Column("unit", sa.String(50), nullable=False),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"], ["ingredients.restaurant_id", "ingredients.id"],
            name="fk_inventory_thresholds_restaurant_ingredient", ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("restaurant_id", "ingredient_id", name="uq_inventory_thresholds_restaurant_ingredient"),
        sa.CheckConstraint(
            "threshold_quantity >= 0 AND threshold_quantity < 100000000",
            name="ck_inventory_thresholds_quantity_range",
        ),
        sa.CheckConstraint("unit ~ '[^[:space:]]'", name="ck_inventory_thresholds_unit"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("inventory_thresholds")
