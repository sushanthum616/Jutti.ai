"""Scoped scalar threshold reads and revision-guarded writes."""
from sqlalchemy import select, update

from app.models import Ingredient, InventoryThreshold


def lock_ingredient_thresholds(session, ingredient_id):
    return list(session.execute(select(InventoryThreshold.__table__).where(
        InventoryThreshold.ingredient_id == ingredient_id,
    ).order_by(InventoryThreshold.id).with_for_update()).mappings())


def update_threshold(session, restaurant_id, ingredient_id, threshold_id,
                     expected_revision, threshold_quantity):
    return list(session.execute(update(InventoryThreshold).where(
        InventoryThreshold.restaurant_id == restaurant_id,
        InventoryThreshold.ingredient_id == ingredient_id,
        InventoryThreshold.id == threshold_id,
        InventoryThreshold.revision == expected_revision,
    ).values(threshold_quantity=threshold_quantity, revision=expected_revision + 1)
      .returning(*InventoryThreshold.__table__.c)).mappings())


def get_threshold_review(session, restaurant_id, ingredient_id):
    # One statement gives a coherent ingredient/policy snapshot.
    return session.execute(select(
        Ingredient.id.label("ingredient_id"),
        Ingredient.restaurant_id.label("restaurant_id"),
        Ingredient.is_active, Ingredient.unit.label("ingredient_unit"),
        InventoryThreshold.id.label("threshold_id"),
        InventoryThreshold.restaurant_id.label("policy_restaurant_id"),
        InventoryThreshold.ingredient_id.label("policy_ingredient_id"),
        InventoryThreshold.threshold_quantity, InventoryThreshold.unit,
        InventoryThreshold.revision,
    ).outerjoin(InventoryThreshold, InventoryThreshold.ingredient_id == Ingredient.id)
      .where(Ingredient.restaurant_id == restaurant_id, Ingredient.id == ingredient_id)
    ).mappings().one_or_none()
