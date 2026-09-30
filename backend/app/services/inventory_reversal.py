"""Atomic full reversals of single-ingredient receipt, waste and adjustment."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Context, Decimal, Inexact, localcontext
import hashlib
import json

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.repositories.inventory_reversal import (
    claim_reversal_operation, get_existing_reversal_operation,
    get_operation_movements, get_original_operation, insert_reversal_movement,
    lock_reversal_actor, lock_reversal_balances, lock_reversal_ingredient,
    original_has_reversal, update_reversal_balance,
)
from app.repositories.inventory_reconciliation import load_inventory_reconciliation
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_adjustment import AdjustmentDelta
from app.schemas.inventory_reversal import InventoryReversalRequest
from app.services.inventory_reconciliation import (
    InventoryReconciliationError, calculate_inventory_reconciliation,
)


class InventoryReversalError(Exception):
    """Safe rejection code with no stored values or credentials."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class InventoryReversalResult:
    """Original compensating entry, never a statement about current stock."""

    restaurant_id: int
    original_operation_id: int
    operation_id: int
    movement_id: int
    ingredient_id: int
    quantity_delta: Decimal
    unit: str
    created_at: datetime


def _validated_request(request):
    return InventoryReversalRequest.model_validate({
        name: getattr(request, name)
        for name in InventoryReversalRequest.model_fields if hasattr(request, name)
    })


def reversal_request_fingerprint(restaurant_id, recorded_by_user_id, request):
    identifier = TypeAdapter(IngredientIdentifier)
    payload = {
        "version": 1, "kind": "reversal",
        "restaurant_id": identifier.validate_python(restaurant_id),
        "recorded_by_user_id": identifier.validate_python(recorded_by_user_id),
        **_validated_request(request).model_dump(mode="json", exclude={"idempotency_key"}),
    }
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")).hexdigest()


def _eligible_original(original, restaurant_id):
    if original is None or original["restaurant_id"] != restaurant_id:
        raise InventoryReversalError("original_operation_not_found")
    if (
        original["kind"] not in {"receipt", "waste", "adjustment"}
        or original["order_id"] is not None or original["reverses_operation_id"] is not None
    ):
        raise InventoryReversalError("original_operation_not_eligible")


def _original_movement(session, original, restaurant_id):
    movements = get_operation_movements(session, original["id"])
    if len(movements) != 1:
        raise InventoryReversalError("original_history_inconsistent")
    movement = movements[0]
    try:
        delta = TypeAdapter(AdjustmentDelta).validate_python(movement["quantity_delta"])
    except ValidationError:
        raise InventoryReversalError("original_history_inconsistent") from None
    if (
        movement["restaurant_id"] != restaurant_id or movement["is_opening"] is not False
        or delta == 0 or not movement["unit"].strip()
        or (original["kind"] == "receipt" and delta <= 0)
        or (original["kind"] == "waste" and delta >= 0)
    ):
        raise InventoryReversalError("original_history_inconsistent")
    return movement


def _reconciled_stock(session, restaurant_id, ingredient_id):
    try:
        stock = calculate_inventory_reconciliation(
            restaurant_id, *load_inventory_reconciliation(session, ingredient_id),
        )
    except InventoryReconciliationError:
        raise InventoryReversalError("reconciliation_failed") from None
    if stock.status != "reconciled":
        raise InventoryReversalError("reconciliation_failed")
    return stock


def record_inventory_reversal(
    session: Session, restaurant_id: int, recorded_by_user_id: int,
    request: InventoryReversalRequest,
) -> InventoryReversalResult:
    """Own a fresh PostgreSQL transaction; actor context is trusted, not authenticated.

    The caller must have reviewed the physical-stock correction. Only complete
    non-order operations are supported; original records are never modified.
    """
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise InventoryReversalError("fresh_session_required")
    bind = session.get_bind()
    if not isinstance(bind, Engine):
        raise InventoryReversalError("engine_bound_session_required")
    if bind.dialect.name != "postgresql":
        raise InventoryReversalError("postgresql_required")
    identifier = TypeAdapter(IngredientIdentifier)
    restaurant_id = identifier.validate_python(restaurant_id)
    recorded_by_user_id = identifier.validate_python(recorded_by_user_id)
    request = _validated_request(request)
    fingerprint = reversal_request_fingerprint(restaurant_id, recorded_by_user_id, request)

    with session.begin():
        connection = session.connection()
        if (
            connection.connection.driver_connection.autocommit
            or connection.get_isolation_level() != "READ COMMITTED"
        ):
            raise InventoryReversalError("read_committed_transaction_required")
        actor = lock_reversal_actor(session, recorded_by_user_id)
        if (
            actor is None or actor["restaurant_id"] != restaurant_id
            or actor["is_active"] is not True or actor["role"] not in {"owner", "manager"}
        ):
            raise InventoryReversalError("actor_not_eligible")

        # Read-only precheck avoids creating a reference to a missing/foreign
        # original. Recheck under its row lock after claiming the unique keys.
        original = get_original_operation(session, request.original_operation_id)
        _eligible_original(original, restaurant_id)
        operation = claim_reversal_operation(
            session, restaurant_id=restaurant_id, kind="reversal",
            reverses_operation_id=request.original_operation_id,
            idempotency_key=request.idempotency_key, request_fingerprint=fingerprint,
            recorded_by_user_id=recorded_by_user_id, reason=request.reason,
        )
        replay = operation is None
        if replay:
            operation = get_existing_reversal_operation(session, restaurant_id, request.idempotency_key)
            if operation is None:
                code = "already_reversed" if original_has_reversal(
                    session, restaurant_id, request.original_operation_id,
                ) else "retry_conflict"
                raise InventoryReversalError(code)
            if (
                operation["kind"] != "reversal" or operation["request_fingerprint"] != fingerprint
                or operation["recorded_by_user_id"] != recorded_by_user_id
                or operation["reason"] != request.reason or operation["order_id"] is not None
                or operation["reverses_operation_id"] != request.original_operation_id
            ):
                raise InventoryReversalError("idempotency_conflict")

        original = get_original_operation(session, request.original_operation_id, lock=True)
        _eligible_original(original, restaurant_id)
        saved = _original_movement(session, original, restaurant_id)
        delta = saved["quantity_delta"].copy_negate()
        if replay:
            movements = get_operation_movements(session, operation["id"])
            if len(movements) != 1:
                raise InventoryReversalError("reversal_history_inconsistent")
            movement = movements[0]
            if (
                movement["restaurant_id"] != restaurant_id
                or movement["ingredient_id"] != saved["ingredient_id"]
                or movement["unit"] != saved["unit"] or movement["is_opening"] is not False
                or movement["quantity_delta"] != delta
            ):
                raise InventoryReversalError("reversal_history_inconsistent")

        ingredient = lock_reversal_ingredient(session, saved["ingredient_id"])
        if ingredient is None or ingredient["restaurant_id"] != restaurant_id:
            raise InventoryReversalError("ingredient_not_found")
        balances = lock_reversal_balances(session, saved["ingredient_id"])
        if not balances:
            raise InventoryReversalError("unknown_stock")
        if len(balances) != 1 or balances[0]["restaurant_id"] != restaurant_id:
            raise InventoryReversalError("stock_ownership_inconsistent")
        if ingredient["unit"] != saved["unit"]:
            raise InventoryReversalError("unit_mismatch")
        stock = _reconciled_stock(session, restaurant_id, saved["ingredient_id"])
        if replay:
            movement_id = movement["id"]
        else:
            with localcontext(Context(prec=40)) as arithmetic:
                arithmetic.traps[Inexact] = True
                quantity = stock.quantity_on_hand + delta
                if quantity < 0:
                    raise InventoryReversalError("insufficient_stock")
                if quantity >= Decimal("100000000"):
                    raise InventoryReversalError("balance_out_of_range")
                quantity = quantity.quantize(Decimal("0.0001"))
            movement_id = insert_reversal_movement(
                session, restaurant_id=restaurant_id, operation_id=operation["id"],
                ingredient_id=saved["ingredient_id"], quantity_delta=delta,
                unit=saved["unit"], is_opening=False,
            )
            update_reversal_balance(session, balances[0]["id"], quantity)
            _reconciled_stock(session, restaurant_id, saved["ingredient_id"])

        result = InventoryReversalResult(
            restaurant_id=restaurant_id, original_operation_id=original["id"],
            operation_id=operation["id"], movement_id=movement_id,
            ingredient_id=saved["ingredient_id"], quantity_delta=delta,
            unit=saved["unit"], created_at=operation["created_at"],
        )
    return result
