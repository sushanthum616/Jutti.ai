"""Read-only single-ingredient balance reconciliation; never repairs stock."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Context, Decimal, Inexact, localcontext
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, StrictStr, TypeAdapter, ValidationError
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.repositories.inventory_reconciliation import load_inventory_reconciliation
from app.schemas.ingredient import IngredientIdentifier, IngredientRead
from app.schemas.inventory import InventoryRead
from app.schemas.inventory_shortage import require_four_places


class InventoryReconciliationError(Exception):
    """Safe structural/configuration error code, not stored record contents."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class InventoryReconciliationResult:
    restaurant_id: int
    ingredient_id: int
    unit: str
    status: Literal["unknown_stock", "uninitialized", "reconciled", "discrepancy"]
    quantity_on_hand: Decimal | None
    ledger_quantity: Decimal | None
    difference: Decimal | None  # Saved balance minus ledger quantity.
    stock_updated_at: datetime | None
    movement_count: int
    opening_operation_id: int | None


class _Movement(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: IngredientIdentifier
    restaurant_id: IngredientIdentifier
    ingredient_id: IngredientIdentifier
    operation_id: IngredientIdentifier
    quantity_delta: Annotated[
        Decimal, Field(strict=True, gt=Decimal("-100000000"), lt=Decimal("100000000"), allow_inf_nan=False),
        AfterValidator(require_four_places),
    ]
    unit: StrictStr
    is_opening: StrictBool


class _Operation(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: IngredientIdentifier
    restaurant_id: IngredientIdentifier
    kind: Literal["opening", "receipt", "adjustment", "waste", "order_consumption", "reversal"]
    order_id: IngredientIdentifier | None
    reverses_operation_id: IngredientIdentifier | None


def calculate_inventory_reconciliation(
    restaurant_id: int, ingredient, balances, movements, operations,
) -> InventoryReconciliationResult:
    """Compare fully loaded records without queries or changes.

    Inputs must contain every balance and movement for this ingredient and each
    referenced operation from one snapshot. Omitted history cannot be inferred.
    This is a balance audit, not authentication or a whole-operation/order audit.
    """
    restaurant_id = TypeAdapter(IngredientIdentifier).validate_python(restaurant_id)
    if ingredient is None:
        raise InventoryReconciliationError("ingredient_not_found")
    try:
        with localcontext(Context(prec=40)) as arithmetic:
            arithmetic.traps[Inexact] = True
            saved_ingredient = IngredientRead.model_validate(ingredient)
            if saved_ingredient.restaurant_id != restaurant_id:
                raise InventoryReconciliationError("ingredient_not_found")
            if not saved_ingredient.unit.strip():
                raise InventoryReconciliationError("invalid_unit")
            stock = [InventoryRead.model_validate(row) for row in balances]
            history = [_Movement.model_validate(row) for row in movements]
            parents = [_Operation.model_validate(row) for row in operations]
            if len(stock) > 1 or any(
                row.restaurant_id != restaurant_id or row.ingredient_id != saved_ingredient.id
                for row in stock
            ):
                raise InventoryReconciliationError("stock_ownership_inconsistent")
            if len({row.id for row in history}) != len(history) or len({
                row.operation_id for row in history
            }) != len(history):
                raise InventoryReconciliationError("duplicate_movement")
            if len({row.id for row in parents}) != len(parents):
                raise InventoryReconciliationError("duplicate_operation")
            by_operation = {row.id: row for row in parents}
            if set(by_operation) != {row.operation_id for row in history}:
                raise InventoryReconciliationError("operation_set_inconsistent")
            for row in history:
                parent = by_operation[row.operation_id]
                if (row.restaurant_id != restaurant_id or row.ingredient_id != saved_ingredient.id
                    or parent.restaurant_id != restaurant_id):
                    raise InventoryReconciliationError("history_ownership_inconsistent")
                if row.unit != saved_ingredient.unit:
                    raise InventoryReconciliationError("unit_mismatch")
                if row.is_opening != (parent.kind == "opening"):
                    raise InventoryReconciliationError("opening_marker_inconsistent")
                if ((row.is_opening and row.quantity_delta < 0)
                    or (not row.is_opening and row.quantity_delta == 0)
                    or (parent.kind == "receipt" and row.quantity_delta <= 0)
                    or (parent.kind in {"waste", "order_consumption"} and row.quantity_delta >= 0)):
                    raise InventoryReconciliationError("movement_sign_inconsistent")
                if (parent.kind == "order_consumption" and parent.order_id is None
                    or parent.kind not in {"order_consumption", "reversal"} and parent.order_id is not None):
                    raise InventoryReconciliationError("order_reference_inconsistent")
                if ((parent.kind == "reversal") != (parent.reverses_operation_id is not None)
                    or parent.reverses_operation_id == parent.id):
                    raise InventoryReconciliationError("reversal_reference_inconsistent")

            opening = [row for row in history if row.is_opening]
            if history and not stock:
                raise InventoryReconciliationError("history_without_stock")
            if history and len(opening) != 1:
                raise InventoryReconciliationError("opening_count_inconsistent")

            reversed_ids = set()
            consumption_orders = set()
            movement_by_operation = {row.operation_id: row for row in history}
            for row in history:
                parent = by_operation[row.operation_id]
                if parent.kind == "order_consumption":
                    if parent.order_id in consumption_orders:
                        raise InventoryReconciliationError("duplicate_order_consumption")
                    consumption_orders.add(parent.order_id)
                if parent.kind == "reversal":
                    original_id = parent.reverses_operation_id
                    original = by_operation.get(original_id)
                    original_movement = movement_by_operation.get(original_id)
                    if (original is None or original_movement is None
                        or original.kind in {"opening", "reversal"}
                        or original_id in reversed_ids
                        or parent.order_id != original.order_id
                        or row.quantity_delta != -original_movement.quantity_delta):
                        raise InventoryReconciliationError("reversal_history_inconsistent")
                    reversed_ids.add(original_id)

            balance = stock[0] if stock else None
            ledger = sum((row.quantity_delta for row in history), Decimal("0")).quantize(Decimal("0.0001")) if history else None
            difference = (balance.quantity_on_hand - ledger).quantize(Decimal("0.0001")) if ledger is not None else None
            status = (
                "unknown_stock" if balance is None else "uninitialized" if not history
                else "reconciled" if difference == 0 else "discrepancy"
            )
            return InventoryReconciliationResult(
                restaurant_id=restaurant_id, ingredient_id=saved_ingredient.id,
                unit=saved_ingredient.unit, status=status,
                quantity_on_hand=balance.quantity_on_hand if balance else None,
                ledger_quantity=ledger, difference=difference,
                stock_updated_at=balance.updated_at if balance else None,
                movement_count=len(history),
                opening_operation_id=opening[0].operation_id if opening else None,
            )
    except ValidationError:
        raise InventoryReconciliationError("stored_record_invalid") from None


def reconcile_inventory(
    session: Session, restaurant_id: int, ingredient_id: int,
) -> InventoryReconciliationResult:
    """Read a single consistent snapshot and always roll back the read transaction.

    Requires a fresh engine-bound PostgreSQL session. No row locks, flush, commit,
    balance repair or operation creation. Authorization belongs to a trusted
    internal caller; no public endpoint is provided.
    """
    identifier = TypeAdapter(IngredientIdentifier)
    restaurant_id = identifier.validate_python(restaurant_id)
    ingredient_id = identifier.validate_python(ingredient_id)
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise InventoryReconciliationError("fresh_session_required")
    bind = session.get_bind()
    if not isinstance(bind, Engine) or bind.dialect.name != "postgresql":
        raise InventoryReconciliationError("postgresql_engine_required")
    try:
        # Set isolation before any query, including the ingredient read. PostgreSQL
        # enforces read-only; repeatable read prevents a mixed balance/ledger view.
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        session.execute(text("SET TRANSACTION READ ONLY"))
        with session.no_autoflush:
            rows = load_inventory_reconciliation(session, ingredient_id)
            return calculate_inventory_reconciliation(restaurant_id, *rows)
    finally:
        session.rollback()
