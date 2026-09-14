from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RecipeItem(Base):
    __tablename__ = "recipe_items"
    __table_args__ = (
        CheckConstraint(
            "quantity_required > 0",
            name="ck_recipe_items_quantity_required_positive",
        ),
        UniqueConstraint(
            "restaurant_id",
            "menu_item_id",
            "ingredient_id",
            name="uq_recipe_items_restaurant_menu_item_ingredient",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id"), nullable=False
    )
    menu_item_id: Mapped[int] = mapped_column(
        ForeignKey("menu_items.id"), nullable=False
    )
    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("ingredients.id"), nullable=False
    )
    quantity_required: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
