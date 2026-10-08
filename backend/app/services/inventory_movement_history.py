"""Read one complete, coherent inventory audit snapshot without changing stock."""

from pydantic import TypeAdapter
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.repositories.inventory_reconciliation import load_inventory_reconciliation
from app.schemas.ingredient import IngredientIdentifier, IngredientRead
from app.schemas.inventory_movement_history import (
    HistoryLimit, HistoryReason, HistoryTimestamp, InventoryMovementHistoryItem,
    InventoryMovementHistoryRead, InventoryMovementHistorySummary,
)
from app.services.inventory_reconciliation import calculate_inventory_reconciliation


class InventoryMovementHistoryError(Exception):
    """A safe error code containing no stored contents or SQL."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _validate_page_arguments(limit, before_movement_id):
    limit = TypeAdapter(HistoryLimit).validate_python(limit)
    if before_movement_id is not None:
        before_movement_id = TypeAdapter(IngredientIdentifier).validate_python(before_movement_id)
    return limit, before_movement_id


def build_inventory_movement_history(
    restaurant_id, ingredient, balances, movements, operations,
    limit=50, before_movement_id=None,
) -> InventoryMovementHistoryRead:
    """Validate full history before selecting the requested descending ID page."""
    limit, before_movement_id = _validate_page_arguments(limit, before_movement_id)
    # One existing calculator owns structural validation and exact arithmetic.
    result = calculate_inventory_reconciliation(
        restaurant_id, ingredient, balances, movements, operations,
    )
    saved_ingredient = IngredientRead.model_validate(ingredient)
    # Validate the raw timestamp too: inherited InventoryRead permits coercion.
    for balance in balances:
        TypeAdapter(HistoryTimestamp).validate_python(balance["updated_at"])
    # Required exposed metadata must fail with safe validation errors, including missing keys.
    for parent in operations:
        TypeAdapter(HistoryReason).validate_python(parent.get("reason"))
        TypeAdapter(HistoryTimestamp).validate_python(parent.get("created_at"))
    parents = {parent["id"]: parent for parent in operations}
    complete = []
    for movement in movements:
        parent = parents[movement["operation_id"]]
        complete.append(InventoryMovementHistoryItem(
            movement_id=movement["id"], operation_id=parent["id"],
            kind=parent["kind"], quantity_delta=movement["quantity_delta"],
            unit=movement["unit"], is_opening=movement["is_opening"],
            operation_recorded_at=parent["created_at"], reason=parent["reason"],
            order_id=parent["order_id"], reverses_operation_id=parent["reverses_operation_id"],
        ))
    eligible = sorted(
        (row for row in complete if before_movement_id is None or row.movement_id < before_movement_id),
        key=lambda row: row.movement_id, reverse=True,
    )
    page = tuple(eligible[:limit])
    return InventoryMovementHistoryRead(
        restaurant_id=result.restaurant_id, ingredient_id=result.ingredient_id,
        name=saved_ingredient.name, unit=saved_ingredient.unit, is_active=saved_ingredient.is_active,
        reconciliation=InventoryMovementHistorySummary(
            status=result.status, quantity_on_hand=result.quantity_on_hand,
            stock_updated_at=result.stock_updated_at, ledger_quantity=result.ledger_quantity,
            difference=result.difference, movement_count=result.movement_count,
            opening_operation_id=result.opening_operation_id,
        ),
        movements=page, limit=limit,
        next_before_movement_id=page[-1].movement_id if len(eligible) > limit else None,
    )


def get_inventory_movement_history(
    session: Session, restaurant_id: int, ingredient_id: int,
    limit=50, before_movement_id=None,
) -> InventoryMovementHistoryRead:
    """Own a fresh PostgreSQL read transaction and materialize before rollback."""
    identifier = TypeAdapter(IngredientIdentifier)
    restaurant_id = identifier.validate_python(restaurant_id)
    ingredient_id = identifier.validate_python(ingredient_id)
    limit, before_movement_id = _validate_page_arguments(limit, before_movement_id)
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise InventoryMovementHistoryError("fresh_session_required")
    bind = session.get_bind()
    if not isinstance(bind, Engine) or bind.dialect.name != "postgresql":
        raise InventoryMovementHistoryError("postgresql_engine_required")
    try:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        session.execute(text("SET TRANSACTION READ ONLY"))
        with session.no_autoflush:
            rows = load_inventory_reconciliation(session, ingredient_id)
            return build_inventory_movement_history(
                restaurant_id, *rows, limit=limit, before_movement_id=before_movement_id,
            )
    finally:
        session.rollback()
