"""Internal opening transaction and deterministic retry identity."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
import hashlib
import json

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.repositories.inventory_opening import (
    claim_opening_operation, get_existing_opening_operation, get_operation_movements,
    ingredient_has_movements, insert_opening_movement, lock_opening_actor,
    lock_opening_balances, lock_opening_ingredient,
)
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory import InventoryRead
from app.schemas.inventory_opening import InventoryOpeningBatchRequest, InventoryOpeningRequest
from app.repositories.inventory_reconciliation import load_inventory_reconciliation
from app.services.inventory_reconciliation import (
    InventoryReconciliationError, calculate_inventory_reconciliation,
)


def opening_request_fingerprint(
    restaurant_id: int,
    recorded_by_user_id: int,
    request: InventoryOpeningRequest,
) -> str:
    """Bind exact review inputs to trusted restaurant/actor context.

    The idempotency key locates the operation and is not part of its content hash.
    Same key/different hash is rejected by the transaction service.
    This function validates IDs, not identity, roles or database ownership.
    """
    identifier = TypeAdapter(IngredientIdentifier)
    restaurant_id = identifier.validate_python(restaurant_id)
    recorded_by_user_id = identifier.validate_python(recorded_by_user_id)
    # model_construct/model_copy can bypass Pydantic validation; do not trust them.
    fields = {
        name: getattr(request, name)
        for name in InventoryOpeningRequest.model_fields if hasattr(request, name)
    }
    validated = InventoryOpeningRequest.model_validate(fields)
    payload = {
        "version": 1,
        "kind": "opening",
        "restaurant_id": restaurant_id,
        "recorded_by_user_id": recorded_by_user_id,
        **validated.model_dump(mode="json", exclude={"idempotency_key"}),
    }
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class InventoryOpeningError(Exception):
    """Safe internal rejection code; contains no stored data or credentials."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class InventoryOpeningResult:
    """Original recorded opening, never a claim about the current balance."""

    restaurant_id: int
    ingredient_id: int
    operation_id: int
    movement_id: int
    opening_quantity: Decimal
    unit: str
    created_at: datetime


def _opening_result(operation, movement) -> InventoryOpeningResult:
    return InventoryOpeningResult(
        restaurant_id=operation["restaurant_id"],
        ingredient_id=movement["ingredient_id"],
        operation_id=operation["id"],
        movement_id=movement["id"],
        opening_quantity=movement["quantity_delta"],
        unit=movement["unit"],
        created_at=operation["created_at"],
    )


def _validate_opening_session(session: Session) -> None:
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise InventoryOpeningError("fresh_session_required")
    bind = session.get_bind()
    if not isinstance(bind, Engine):
        raise InventoryOpeningError("engine_bound_session_required")
    if bind.dialect.name != "postgresql":
        raise InventoryOpeningError("postgresql_required")


def _lock_eligible_opening_actor(session: Session, restaurant_id: int, actor_id: int) -> None:
    connection = session.connection()
    if (
        connection.connection.driver_connection.autocommit
        or connection.get_isolation_level() != "READ COMMITTED"
    ):
        raise InventoryOpeningError("read_committed_transaction_required")
    actor = lock_opening_actor(session, actor_id)
    if (
        actor is None or actor["restaurant_id"] != restaurant_id
        or actor["is_active"] is not True or actor["role"] not in {"owner", "manager"}
    ):
        raise InventoryOpeningError("actor_not_eligible")


def _claim_opening(session: Session, restaurant_id: int, actor_id: int, request: InventoryOpeningRequest):
    """Return the operation and an original result for a validated replay."""
    fingerprint = opening_request_fingerprint(restaurant_id, actor_id, request)
    operation = claim_opening_operation(
        session, restaurant_id=restaurant_id, kind="opening",
        idempotency_key=request.idempotency_key, request_fingerprint=fingerprint,
        recorded_by_user_id=actor_id, reason=request.reason,
    )
    if operation is not None:
        return operation, None
    # ON CONFLICT waits for a concurrent claim. This following READ COMMITTED
    # statement sees its committed row; no failed transaction needs recovering.
    operation = get_existing_opening_operation(session, restaurant_id, request.idempotency_key)
    if operation is None:
        raise InventoryOpeningError("retry_conflict")
    if (
        operation["request_fingerprint"] != fingerprint
        or operation["kind"] != "opening"
        or operation["recorded_by_user_id"] != actor_id
        or operation["reason"] != request.reason
        or operation["order_id"] is not None
        or operation["reverses_operation_id"] is not None
    ):
        raise InventoryOpeningError("idempotency_conflict")
    movements = get_operation_movements(session, operation["id"])
    if len(movements) != 1:
        raise InventoryOpeningError("opening_history_inconsistent")
    movement = movements[0]
    if (
        movement["restaurant_id"] != restaurant_id
        or movement["ingredient_id"] != request.ingredient_id
        or movement["is_opening"] is not True
        or movement["quantity_delta"] != request.expected_quantity_on_hand
        or movement["unit"] != request.expected_unit
    ):
        raise InventoryOpeningError("opening_history_inconsistent")
    return operation, _opening_result(operation, movement)


def _checked_opening_balance(restaurant_id: int, ingredient, balances) -> InventoryRead:
    if ingredient is None or ingredient["restaurant_id"] != restaurant_id:
        raise InventoryOpeningError("ingredient_not_found")
    if not balances:
        raise InventoryOpeningError("unknown_stock")
    if len(balances) != 1 or balances[0]["restaurant_id"] != restaurant_id:
        raise InventoryOpeningError("stock_ownership_inconsistent")
    try:
        return InventoryRead.model_validate(dict(balances[0]))
    except ValidationError:
        raise InventoryOpeningError("saved_stock_invalid") from None


def _record_new_opening(session, restaurant_id, request, operation, ingredient, balance):
    if (
        ingredient["unit"] != request.expected_unit
        or balance.quantity_on_hand != request.expected_quantity_on_hand
        or balance.updated_at != request.expected_updated_at
    ):
        raise InventoryOpeningError("review_snapshot_changed")
    if ingredient_has_movements(session, request.ingredient_id):
        raise InventoryOpeningError("stock_history_already_exists")
    movement_id = insert_opening_movement(
        session, restaurant_id=restaurant_id, operation_id=operation["id"],
        ingredient_id=request.ingredient_id,
        quantity_delta=balance.quantity_on_hand, unit=ingredient["unit"], is_opening=True,
    )
    return InventoryOpeningResult(
        restaurant_id=restaurant_id, ingredient_id=request.ingredient_id,
        operation_id=operation["id"], movement_id=movement_id,
        opening_quantity=balance.quantity_on_hand, unit=ingredient["unit"],
        created_at=operation["created_at"],
    )


def record_inventory_opening(
    session: Session,
    restaurant_id: int,
    recorded_by_user_id: int,
    request: InventoryOpeningRequest,
) -> InventoryOpeningResult:
    """Record one reviewed balance, preserving the single-opening retry contract.

    Requires a fresh engine-bound PostgreSQL session and trusted actor context.
    Checks active scoped owner/manager eligibility; this is not authentication.
    Owns one transaction. Use record_inventory_opening_batch for atomic batches.
    """
    _validate_opening_session(session)
    identifier = TypeAdapter(IngredientIdentifier)
    restaurant_id = identifier.validate_python(restaurant_id)
    recorded_by_user_id = identifier.validate_python(recorded_by_user_id)
    request = InventoryOpeningRequest.model_validate({
        name: getattr(request, name)
        for name in InventoryOpeningRequest.model_fields if hasattr(request, name)
    })
    with session.begin():
        _lock_eligible_opening_actor(session, restaurant_id, recorded_by_user_id)
        operation, result = _claim_opening(session, restaurant_id, recorded_by_user_id, request)
        if result is None:
            ingredient = lock_opening_ingredient(session, request.ingredient_id)
            # Preserve the existing ingredient-not-found error before stock checks.
            if ingredient is None or ingredient["restaurant_id"] != restaurant_id:
                raise InventoryOpeningError("ingredient_not_found")
            balance = _checked_opening_balance(
                restaurant_id, ingredient, lock_opening_balances(session, request.ingredient_id),
            )
            result = _record_new_opening(
                session, restaurant_id, request, operation, ingredient, balance,
            )
    return result


def record_inventory_opening_batch(
    session: Session,
    restaurant_id: int,
    recorded_by_user_id: int,
    request: InventoryOpeningBatchRequest,
) -> tuple[InventoryOpeningResult, ...]:
    """Commit all new openings together, returning original results in input order.

    Valid per-item retries are allowed, including mixed existing/new selections.
    Previously committed openings survive a failed batch. All selected balances
    must reconcile before success, even for an all-replay batch. No balances,
    timestamps or orders are changed. Trusted internal execution only.
    """
    _validate_opening_session(session)
    identifier = TypeAdapter(IngredientIdentifier)
    restaurant_id = identifier.validate_python(restaurant_id)
    recorded_by_user_id = identifier.validate_python(recorded_by_user_id)
    request = InventoryOpeningBatchRequest.model_validate({"items": getattr(request, "items", None)})
    by_ingredient = sorted(request.items, key=lambda item: item.ingredient_id)

    with session.begin():
        _lock_eligible_opening_actor(session, restaurant_id, recorded_by_user_id)
        # Finish ALL unique-key claims before taking any ingredient lock.
        # A fixed UUID order also prevents overlapping batches claiming keys
        # in opposite orders. Single-opening calls use the same key-first order.
        claimed = {}
        for item in sorted(request.items, key=lambda item: item.idempotency_key.int):
            claimed[item.ingredient_id] = _claim_opening(
                session, restaurant_id, recorded_by_user_id, item,
            )

        ingredients = {}
        for item in by_ingredient:
            ingredient = lock_opening_ingredient(session, item.ingredient_id)
            if ingredient is None or ingredient["restaurant_id"] != restaurant_id:
                raise InventoryOpeningError("ingredient_not_found")
            ingredients[item.ingredient_id] = ingredient
        balances = {
            item.ingredient_id: _checked_opening_balance(
                restaurant_id, ingredients[item.ingredient_id],
                lock_opening_balances(session, item.ingredient_id),
            )
            for item in by_ingredient
        }
        results = {}
        for item in by_ingredient:
            operation, result = claimed[item.ingredient_id]
            if result is None:
                result = _record_new_opening(
                    session, restaurant_id, item, operation,
                    ingredients[item.ingredient_id], balances[item.ingredient_id],
                )
            results[item.ingredient_id] = result

        # Retain every ingredient/balance lock through reconciliation and commit.
        # Future writers must follow the same locks. The standalone read service
        # owns another transaction, so reuse its loader and pure calculator here.
        for item in by_ingredient:
            try:
                reconciliation = calculate_inventory_reconciliation(
                    restaurant_id, *load_inventory_reconciliation(session, item.ingredient_id),
                )
            except InventoryReconciliationError:
                raise InventoryOpeningError("reconciliation_failed") from None
            if reconciliation.status != "reconciled":
                raise InventoryOpeningError("reconciliation_failed")
    return tuple(results[item.ingredient_id] for item in request.items)
