"""Signed stock deltas; these mappings do not implement balance mutation."""

from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, ForeignKey, ForeignKeyConstraint, Index,
    Numeric, String, UniqueConstraint, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        UniqueConstraint(
            "restaurant_id", "operation_id", "ingredient_id",
            name="uq_inventory_movements_operation_ingredient",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "operation_id"],
            ["inventory_operations.restaurant_id", "inventory_operations.id"],
            name="fk_inventory_movements_restaurant_operation", ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"], ["ingredients.restaurant_id", "ingredients.id"],
            name="fk_inventory_movements_restaurant_ingredient", ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["inventory.restaurant_id", "inventory.ingredient_id"],
            name="fk_inventory_movements_restaurant_inventory", ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(is_opening AND quantity_delta >= 0) OR "
            "(NOT is_opening AND quantity_delta <> 0)",
            name="ck_inventory_movements_opening_delta",
        ),
        # The upper bound also rejects PostgreSQL Numeric NaN.
        CheckConstraint(
            "quantity_delta > -100000000 AND quantity_delta < 100000000",
            name="ck_inventory_movements_delta_range",
        ),
        CheckConstraint("unit ~ '[^[:space:]]'", name="ck_inventory_movements_unit"),
        Index(
            "uq_inventory_movements_opening",
            "restaurant_id", "ingredient_id", unique=True,
            postgresql_where=text("is_opening"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False,
    )
    operation_id: Mapped[int] = mapped_column(nullable=False)
    ingredient_id: Mapped[int] = mapped_column(nullable=False)
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(50), nullable=False)
    # Required explicitly: omission must not silently turn an opening into a mutation.
    is_opening: Mapped[bool] = mapped_column(Boolean, nullable=False)
