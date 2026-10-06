"""One scalar snapshot of selected ingredients and all relevant child facts."""
from collections.abc import Mapping

from sqlalchemy import cast, literal, null, or_, select, true, union_all
from sqlalchemy.orm import Session

from app.models.ingredient import Ingredient
from app.models.inventory import Inventory
from app.models.inventory_threshold import InventoryThreshold
from app.models.restaurant import Restaurant


# Every arm has the same SQL types, including its unused NULL fields. Avoid JSON
# conversion and ORM identity loading so Decimal, timestamps and duplicates survive.
_FACT_TYPES = {
    "row_id": Ingredient.__table__.c.id.type,
    "restaurant_id": Ingredient.__table__.c.restaurant_id.type,
    "ingredient_id": Inventory.__table__.c.ingredient_id.type,
    "name": Ingredient.__table__.c.name.type,
    "unit": Ingredient.__table__.c.unit.type,
    "is_active": Ingredient.__table__.c.is_active.type,
    "quantity_on_hand": Inventory.__table__.c.quantity_on_hand.type,
    "updated_at": Inventory.__table__.c.updated_at.type,
    "threshold_quantity": InventoryThreshold.__table__.c.threshold_quantity.type,
}


def get_inventory_low_stock_rows(
    session: Session, restaurant_id: int,
) -> list[Mapping]:
    """Consume one SELECT without flushing or managing the caller transaction."""
    ingredient = Ingredient.__table__
    inventory = Inventory.__table__
    threshold = InventoryThreshold.__table__
    restaurant = Restaurant.__table__
    selected_ids = select(ingredient.c.id).where(ingredient.c.restaurant_id == restaurant_id)

    def arm(tag, table, fields, scope):
        columns = [literal(tag).label("fact_tag")]
        columns.extend(
            (fields[name] if name in fields else cast(null(), sql_type)).label(name)
            for name, sql_type in _FACT_TYPES.items()
        )
        return select(*columns).select_from(table).where(scope)

    facts = union_all(
        arm("ingredient", ingredient, {
            "row_id": ingredient.c.id, "restaurant_id": ingredient.c.restaurant_id,
            "name": ingredient.c.name, "unit": ingredient.c.unit,
            "is_active": ingredient.c.is_active,
        }, ingredient.c.restaurant_id == restaurant_id),
        arm("inventory", inventory, {
            "row_id": inventory.c.id, "restaurant_id": inventory.c.restaurant_id,
            "ingredient_id": inventory.c.ingredient_id,
            "quantity_on_hand": inventory.c.quantity_on_hand, "updated_at": inventory.c.updated_at,
        }, or_(inventory.c.restaurant_id == restaurant_id, inventory.c.ingredient_id.in_(selected_ids))),
        arm("threshold", threshold, {
            "row_id": threshold.c.id, "restaurant_id": threshold.c.restaurant_id,
            "ingredient_id": threshold.c.ingredient_id,
            "threshold_quantity": threshold.c.threshold_quantity, "unit": threshold.c.unit,
        }, or_(threshold.c.restaurant_id == restaurant_id, threshold.c.ingredient_id.in_(selected_ids))),
    ).subquery("low_stock_facts")
    anchor = select(restaurant.c.id.label("selected_restaurant_id")).where(
        restaurant.c.id == restaurant_id
    ).subquery("selected_restaurant")
    statement = select(anchor.c.selected_restaurant_id, *facts.c).select_from(
        anchor.outerjoin(facts, true())
    )
    with session.no_autoflush:
        return list(session.execute(statement).mappings())
