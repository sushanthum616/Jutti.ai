"""Explicit configured threshold; absence is represented only by no row.

The unit is a snapshot. Current-unit agreement and authorized configuration are
future service responsibilities; this table does not require recorded stock.
"""
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Integer, Numeric, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class InventoryThreshold(Base):
    __tablename__ = "inventory_thresholds"
    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            name="fk_inventory_thresholds_restaurant_ingredient",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("restaurant_id", "ingredient_id", name="uq_inventory_thresholds_restaurant_ingredient"),
        UniqueConstraint("restaurant_id", "ingredient_id", "id", name="uq_inventory_thresholds_scope_id"),
        CheckConstraint(
            "threshold_quantity >= 0 AND threshold_quantity < 100000000",
            name="ck_inventory_thresholds_quantity_range",
        ),
        CheckConstraint("unit ~ '[^[:space:]]'", name="ck_inventory_thresholds_unit"),
        CheckConstraint("revision > 0", name="ck_inventory_thresholds_revision_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False)
    ingredient_id: Mapped[int] = mapped_column(nullable=False)
    threshold_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(50), nullable=False)
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, server_default=text("1"))
