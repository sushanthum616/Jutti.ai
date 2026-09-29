"""Internal atomic wastes; no public endpoint or implicit initialization."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Context, Decimal, Inexact, localcontext
import hashlib
import json

from pydantic import TypeAdapter
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.repositories.inventory_waste import (
    claim_waste_operation, get_existing_waste_operation, get_operation_movements,
    insert_waste_movement, lock_waste_actor, lock_waste_balances,
    lock_waste_ingredient, update_waste_balance,
)
from app.repositories.inventory_reconciliation import load_inventory_reconciliation
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_waste import InventoryWasteRequest
from app.services.inventory_reconciliation import (
    InventoryReconciliationError, calculate_inventory_reconciliation,
)


class InventoryWasteError(Exception):
    """Safe rejection code, without stored values or credentials."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class InventoryWasteResult:
    """Original waste evidence, not the ingredient's current balance."""

    restaurant_id: int
    ingredient_id: int
    operation_id: int
    movement_id: int
    quantity_wasted: Decimal
    unit: str
    created_at: datetime


def _validated_request(request) -> InventoryWasteRequest:
    return InventoryWasteRequest.model_validate({
        name: getattr(request, name)
        for name in InventoryWasteRequest.model_fields if hasattr(request, name)
    })


def waste_request_fingerprint(restaurant_id, recorded_by_user_id, request) -> str:
    identifier = TypeAdapter(IngredientIdentifier)
    payload = {
        "version": 1,
        "kind": "waste",
        "restaurant_id": identifier.validate_python(restaurant_id),
        "recorded_by_user_id": identifier.validate_python(recorded_by_user_id),
        **_validated_request(request).model_dump(mode="json", exclude={"idempotency_key"}),
    }
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")).hexdigest()


def _reconciled_stock(session, restaurant_id, ingredient_id):
    try:
        result = calculate_inventory_reconciliation(
            restaurant_id, *load_inventory_reconciliation(session, ingredient_id),
        )
    except InventoryReconciliationError:
        raise InventoryWasteError("reconciliation_failed") from None
    if result.status == "uninitialized":
        raise InventoryWasteError("stock_not_initialized")
    if result.status != "reconciled":
        raise InventoryWasteError("reconciliation_failed")
    return result


def record_inventory_waste(
    session: Session,
    restaurant_id: int,
    recorded_by_user_id: int,
    request: InventoryWasteRequest,
) -> InventoryWasteResult:
    """Own one READ COMMITTED transaction on a fresh PostgreSQL session.

    Actor context is trusted, not authenticated here. All writers must claim
    keys before ingredient/balance locks. Replays return original evidence only
    after eligibility and current ledger checks; they never deduct stock twice.
    """
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise InventoryWasteError("fresh_session_required")
    bind = session.get_bind()
    if not isinstance(bind, Engine):
        raise InventoryWasteError("engine_bound_session_required")
    if bind.dialect.name != "postgresql":
        raise InventoryWasteError("postgresql_required")
    identifier = TypeAdapter(IngredientIdentifier)
    restaurant_id = identifier.validate_python(restaurant_id)
    recorded_by_user_id = identifier.validate_python(recorded_by_user_id)
    request = _validated_request(request)
    fingerprint = waste_request_fingerprint(restaurant_id, recorded_by_user_id, request)

    with session.begin():
        connection = session.connection()
        if (
            connection.connection.driver_connection.autocommit
            or connection.get_isolation_level() != "READ COMMITTED"
        ):
            raise InventoryWasteError("read_committed_transaction_required")
        actor = lock_waste_actor(session, recorded_by_user_id)
        if (
            actor is None or actor["restaurant_id"] != restaurant_id
            or actor["is_active"] is not True or actor["role"] not in {"owner", "manager"}
        ):
            raise InventoryWasteError("actor_not_eligible")

        operation = claim_waste_operation(
            session, restaurant_id=restaurant_id, kind="waste",
            idempotency_key=request.idempotency_key, request_fingerprint=fingerprint,
            recorded_by_user_id=recorded_by_user_id, reason=request.reason,
        )
        replay = operation is None
        movement = None
        if replay:
            operation = get_existing_waste_operation(session, restaurant_id, request.idempotency_key)
            if operation is None:
                raise InventoryWasteError("retry_conflict")
            if (
                operation["request_fingerprint"] != fingerprint
                or operation["kind"] != "waste"
                or operation["recorded_by_user_id"] != recorded_by_user_id
                or operation["reason"] != request.reason
                or operation["order_id"] is not None
                or operation["reverses_operation_id"] is not None
            ):
                raise InventoryWasteError("idempotency_conflict")
            movements = get_operation_movements(session, operation["id"])
            if len(movements) != 1:
                raise InventoryWasteError("waste_history_inconsistent")
            movement = movements[0]
            if (
                movement["restaurant_id"] != restaurant_id
                or movement["ingredient_id"] != request.ingredient_id
                or movement["is_opening"] is not False
                or movement["quantity_delta"] != request.quantity.copy_negate()
                or movement["unit"] != request.unit
            ):
                raise InventoryWasteError("waste_history_inconsistent")

        ingredient = lock_waste_ingredient(session, request.ingredient_id)
        if ingredient is None or ingredient["restaurant_id"] != restaurant_id:
            raise InventoryWasteError("ingredient_not_found")
        balances = lock_waste_balances(session, request.ingredient_id)
        if not balances:
            raise InventoryWasteError("unknown_stock")
        if len(balances) != 1 or balances[0]["restaurant_id"] != restaurant_id:
            raise InventoryWasteError("stock_ownership_inconsistent")
        if ingredient["unit"] != request.unit:
            raise InventoryWasteError("unit_mismatch")
        stock = _reconciled_stock(session, restaurant_id, request.ingredient_id)

        if replay:
            movement_id = movement["id"]
        else:
            with localcontext(Context(prec=40)) as arithmetic:
                arithmetic.traps[Inexact] = True
                quantity = stock.quantity_on_hand - request.quantity
                if quantity < 0:
                    raise InventoryWasteError("insufficient_stock")
                quantity = quantity.quantize(Decimal("0.0001"))
            movement_id = insert_waste_movement(
                session, restaurant_id=restaurant_id, operation_id=operation["id"],
                ingredient_id=request.ingredient_id, quantity_delta=request.quantity.copy_negate(),
                unit=request.unit, is_opening=False,
            )
            update_waste_balance(session, balances[0]["id"], quantity)
            _reconciled_stock(session, restaurant_id, request.ingredient_id)

        result = InventoryWasteResult(
            restaurant_id=restaurant_id, ingredient_id=request.ingredient_id,
            operation_id=operation["id"], movement_id=movement_id,
            quantity_wasted=request.quantity, unit=request.unit,
            created_at=operation["created_at"],
        )
    return result
