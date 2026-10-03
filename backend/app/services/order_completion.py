"""Pure requirements and internal atomic order completion; no public endpoint."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Context, Decimal, DecimalException, Inexact, localcontext
import hashlib
import json

from pydantic import BaseModel, TypeAdapter, ValidationError

from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.repositories.order_completion import (
    claim_completion_operation, completion_has_reversal, get_completion_items,
    get_completion_order, get_completion_recipes, get_existing_completion_operation,
    get_operation_movements, insert_completion_movement, lock_completion_actor,
    lock_completion_balances, lock_completion_ingredient, lock_completion_menu,
    mark_order_completed, order_has_consumption, update_completion_balance,
)
from app.repositories.inventory_reconciliation import load_inventory_reconciliation
from app.schemas import (
    IngredientRead, MenuItemRead, OrderItemRead, OrderRead, RecipeItemRead,
    OrderCompletionMovement, OrderCompletionRequest, OrderCompletionResult,
)
from app.schemas.ingredient import IngredientIdentifier
from app.services.inventory_reconciliation import (
    InventoryReconciliationError, calculate_inventory_reconciliation,
)


class OrderCompletionError(Exception):
    """Safe rejection code; never expose saved records or validation details."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class OrderIngredientRequirement:
    """One exact positive requirement in the ingredient's saved canonical unit."""

    ingredient_id: int
    unit: str
    quantity_required: Decimal


def _validate_record(schema: type[BaseModel], record: Mapping[str, object]):
    # Require loaded mappings, not ORM objects that could lazily query. Copy raw
    # fields through validation; existing model instances cannot bypass checks.
    if not isinstance(record, Mapping):
        raise ValueError("Loaded record mapping required")
    return schema.model_validate(dict(record))


def calculate_order_requirements(
    restaurant_id: int,
    order: Mapping[str, object],
    order_items: Iterable[Mapping[str, object]],
    menu_items: Iterable[Mapping[str, object]],
    recipe_rows: Iterable[tuple[Mapping[str, object], Mapping[str, object] | None]],
) -> tuple[OrderIngredientRequirement, ...]:
    """Calculate a new completion's full requirements from locked-input snapshots.

    The caller must supply the intended order, all its lines, each
    referenced menu once and every current recipe row joined to its ingredient.
    Do not scope-filter away inconsistent children. Complete inputs and compatible
    order/menu/ingredient locks are caller responsibilities; this function cannot
    detect an omitted line or a partially omitted recipe.

    This is not for replay: retries must use saved movements. It validates neither
    actor eligibility nor stock/ledger readiness, and never completes an order.
    """
    try:
        restaurant_id = TypeAdapter(IngredientIdentifier).validate_python(restaurant_id)
        # Keep validation and arithmetic independent of the caller's Decimal
        # context. Int32 line IDs/quantities and Numeric(12,4) recipe quantities
        # fit within 40 significant digits; reject any inexact operation.
        with localcontext(Context(prec=40)) as arithmetic:
            arithmetic.traps[Inexact] = True
            saved_order = _validate_record(OrderRead, order)
            if saved_order.restaurant_id != restaurant_id:
                raise OrderCompletionError("order_scope_mismatch")
            if saved_order.status != "open" or saved_order.completed_at is not None:
                raise OrderCompletionError("order_not_open")

            line_ids: set[int] = set()
            units_by_menu: dict[int, int] = {}
            for item in order_items:
                line = _validate_record(OrderItemRead, item)
                if (
                    line.restaurant_id != restaurant_id
                    or line.order_id != saved_order.id or line.id in line_ids
                ):
                    raise OrderCompletionError("order_items_inconsistent")
                line_ids.add(line.id)
                units_by_menu[line.menu_item_id] = units_by_menu.get(line.menu_item_id, 0) + line.quantity
            if not line_ids:
                raise OrderCompletionError("empty_order")

            menus: set[int] = set()
            for menu in menu_items:
                saved = _validate_record(MenuItemRead, menu)
                if (
                    saved.restaurant_id != restaurant_id
                    or saved.id not in units_by_menu or saved.id in menus
                ):
                    raise OrderCompletionError("menu_items_inconsistent")
                if not saved.is_active:
                    raise OrderCompletionError("menu_inactive")
                menus.add(saved.id)
            if menus != units_by_menu.keys():
                raise OrderCompletionError("menu_not_found")

            ingredients: dict[int, IngredientRead] = {}
            recipe_ids: set[int] = set()
            pairs: set[tuple[int, int]] = set()
            covered_menus: set[int] = set()
            totals: dict[int, Decimal] = {}
            for recipe, ingredient in recipe_rows:
                saved_recipe = _validate_record(RecipeItemRead, recipe)
                if ingredient is None:
                    raise OrderCompletionError("ingredient_not_found")
                saved_ingredient = _validate_record(IngredientRead, ingredient)
                pair = (saved_recipe.menu_item_id, saved_recipe.ingredient_id)
                if (
                    saved_recipe.restaurant_id != restaurant_id
                    or saved_recipe.menu_item_id not in menus
                    or saved_ingredient.restaurant_id != restaurant_id
                    or saved_recipe.ingredient_id != saved_ingredient.id
                    or not saved_ingredient.unit.strip()
                    or saved_recipe.id in recipe_ids or pair in pairs
                ):
                    raise OrderCompletionError("recipe_data_inconsistent")
                if not saved_ingredient.is_active:
                    raise OrderCompletionError("ingredient_inactive")
                previous = ingredients.get(saved_ingredient.id)
                if previous is not None and previous != saved_ingredient:
                    raise OrderCompletionError("recipe_data_inconsistent")
                ingredients[saved_ingredient.id] = saved_ingredient
                recipe_ids.add(saved_recipe.id)
                pairs.add(pair)
                covered_menus.add(saved_recipe.menu_item_id)
                amount = units_by_menu[saved_recipe.menu_item_id] * saved_recipe.quantity_required
                total = totals.get(saved_ingredient.id, Decimal("0")) + amount
                # All terms are positive. Reject overflow early; never split
                # movements or inherit the unbounded preview aggregate contract.
                if total >= Decimal("100000000"):
                    raise OrderCompletionError("requirement_out_of_range")
                totals[saved_ingredient.id] = total
            if covered_menus != menus:
                raise OrderCompletionError("recipe_incomplete")

            return tuple(
                OrderIngredientRequirement(
                    ingredient_id=ingredient_id, unit=ingredients[ingredient_id].unit,
                    quantity_required=totals[ingredient_id].quantize(Decimal("0.0001")),
                )
                for ingredient_id in sorted(totals)
            )
    except (ValidationError, ValueError, TypeError, OverflowError, DecimalException):
        raise OrderCompletionError("invalid_completion_data") from None


def completion_request_fingerprint(restaurant_id, recorded_by_user_id, request) -> str:
    identifier = TypeAdapter(IngredientIdentifier)
    request = OrderCompletionRequest.model_validate(request)
    payload = {
        "version": 1, "kind": "order_consumption",
        "restaurant_id": identifier.validate_python(restaurant_id),
        "recorded_by_user_id": identifier.validate_python(recorded_by_user_id),
        **request.model_dump(mode="json", exclude={"idempotency_key"}),
    }
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")).hexdigest()


def _reconciled_completion_stock(session, restaurant_id, ingredient_id):
    try:
        stock = calculate_inventory_reconciliation(
            restaurant_id, *load_inventory_reconciliation(session, ingredient_id),
        )
    except (InventoryReconciliationError, ValidationError, DecimalException):
        raise OrderCompletionError("reconciliation_failed") from None
    if stock.status == "uninitialized":
        raise OrderCompletionError("stock_not_initialized")
    if stock.status != "reconciled":
        raise OrderCompletionError("reconciliation_failed")
    return stock


def _saved_completion_movements(session, operation, restaurant_id):
    try:
        movements = []
        for row in get_operation_movements(session, operation["id"]):
            if (
                row["restaurant_id"] != restaurant_id
                or row["operation_id"] != operation["id"] or row["is_opening"] is not False
            ):
                raise OrderCompletionError("completion_history_inconsistent")
            movements.append(OrderCompletionMovement(
                movement_id=row["id"], ingredient_id=row["ingredient_id"],
                quantity_delta=row["quantity_delta"], unit=row["unit"],
            ))
        movements.sort(key=lambda row: row.ingredient_id)
        if (
            not movements or len({m.ingredient_id for m in movements}) != len(movements)
            or len({m.movement_id for m in movements}) != len(movements)
        ):
            raise OrderCompletionError("completion_history_inconsistent")
        return tuple(movements)
    except ValidationError:
        raise OrderCompletionError("completion_history_inconsistent") from None


def _record_order_completion(
    session: Session, restaurant_id: int, recorded_by_user_id: int,
    request: OrderCompletionRequest,
) -> OrderCompletionResult:
    """Complete one order atomically; trusted internal context is not authentication.

    Own a fresh engine-bound PostgreSQL READ COMMITTED transaction. Compatible
    writers must lock orders before line edits and menus before recipe edits.
    Same-key replay returns saved evidence after eligibility/reconciliation checks.
    """
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise OrderCompletionError("fresh_session_required")
    bind = session.get_bind()
    if not isinstance(bind, Engine):
        raise OrderCompletionError("engine_bound_session_required")
    if bind.dialect.name != "postgresql":
        raise OrderCompletionError("postgresql_required")
    identifier = TypeAdapter(IngredientIdentifier)
    restaurant_id = identifier.validate_python(restaurant_id)
    recorded_by_user_id = identifier.validate_python(recorded_by_user_id)
    request = OrderCompletionRequest.model_validate(request)
    fingerprint = completion_request_fingerprint(restaurant_id, recorded_by_user_id, request)

    with session.begin():
        connection = session.connection()
        if (
            connection.connection.driver_connection.autocommit
            or connection.get_isolation_level() != "READ COMMITTED"
        ):
            raise OrderCompletionError("read_committed_transaction_required")
        actor = lock_completion_actor(session, recorded_by_user_id)
        if (
            actor is None or actor["restaurant_id"] != restaurant_id
            or actor["is_active"] is not True or actor["role"] not in {"owner", "manager"}
        ):
            raise OrderCompletionError("actor_not_eligible")
        order = get_completion_order(session, request.order_id)
        if order is None or order["restaurant_id"] != restaurant_id:
            raise OrderCompletionError("order_not_found")
        operation = claim_completion_operation(
            session, restaurant_id=restaurant_id, kind="order_consumption",
            order_id=request.order_id, idempotency_key=request.idempotency_key,
            request_fingerprint=fingerprint, recorded_by_user_id=recorded_by_user_id,
            reason=request.reason,
        )
        replay = operation is None
        if replay:
            operation = get_existing_completion_operation(session, restaurant_id, request.idempotency_key)
            if operation is None:
                code = "already_consumed" if order_has_consumption(
                    session, restaurant_id, request.order_id,
                ) else "retry_conflict"
                raise OrderCompletionError(code)
            if (
                operation["kind"] != "order_consumption"
                or operation["request_fingerprint"] != fingerprint
                or operation["order_id"] != request.order_id
                or operation["recorded_by_user_id"] != recorded_by_user_id
                or operation["reason"] != request.reason
                or operation["reverses_operation_id"] is not None
            ):
                raise OrderCompletionError("idempotency_conflict")

        order = get_completion_order(session, request.order_id, lock=True)
        if order is None or order["restaurant_id"] != restaurant_id:
            raise OrderCompletionError("order_not_found")
        try:
            saved_order = OrderRead.model_validate(order)
        except ValidationError:
            raise OrderCompletionError("invalid_completion_data") from None
        movements = ()
        if replay:
            if saved_order.status != "completed" or saved_order.completed_at is None:
                raise OrderCompletionError("completion_history_inconsistent")
            if completion_has_reversal(session, operation["id"]):
                raise OrderCompletionError("completion_history_inconsistent")
            movements = _saved_completion_movements(session, operation, restaurant_id)
            ingredient_ids = [m.ingredient_id for m in movements]
        else:
            if saved_order.status != "open" or saved_order.completed_at is not None:
                raise OrderCompletionError("order_not_open")
            items = get_completion_items(session, request.order_id)
            try:
                validated_items = [OrderItemRead.model_validate(row) for row in items]
            except ValidationError:
                raise OrderCompletionError("invalid_completion_data") from None
            menu_ids = sorted({row.menu_item_id for row in validated_items})
            menus = []
            for menu_id in menu_ids:
                menu = lock_completion_menu(session, menu_id)
                if menu is None:
                    raise OrderCompletionError("menu_not_found")
                menus.append(menu)
            recipes = get_completion_recipes(session, menu_ids)
            ingredient_ids = sorted({row["ingredient_id"] for row in recipes})

        # Lock all ingredient parents before any balances, in increasing ID order.
        ingredients = {}
        for ingredient_id in ingredient_ids:
            ingredient = lock_completion_ingredient(session, ingredient_id)
            if ingredient is None or ingredient["restaurant_id"] != restaurant_id:
                raise OrderCompletionError("ingredient_not_found")
            ingredients[ingredient_id] = ingredient
        if not replay:
            requirements = calculate_order_requirements(
                restaurant_id, order, items, menus,
                [(row, ingredients.get(row["ingredient_id"])) for row in recipes],
            )
            deltas = {r.ingredient_id: (r.quantity_required.copy_negate(), r.unit) for r in requirements}
        else:
            deltas = {m.ingredient_id: (m.quantity_delta, m.unit) for m in movements}

        balances = {}
        for ingredient_id in ingredient_ids:
            rows = lock_completion_balances(session, ingredient_id)
            if not rows:
                raise OrderCompletionError("unknown_stock")
            if len(rows) != 1 or rows[0]["restaurant_id"] != restaurant_id:
                raise OrderCompletionError("stock_ownership_inconsistent")
            if ingredients[ingredient_id]["unit"] != deltas[ingredient_id][1]:
                raise OrderCompletionError("unit_mismatch")
            balances[ingredient_id] = rows[0]
        stocks = {
            ingredient_id: _reconciled_completion_stock(session, restaurant_id, ingredient_id)
            for ingredient_id in ingredient_ids
        }

        if not replay:
            quantities = {}
            with localcontext(Context(prec=40)) as arithmetic:
                arithmetic.traps[Inexact] = True
                for ingredient_id, (delta, _) in deltas.items():
                    value = stocks[ingredient_id].quantity_on_hand + delta
                    if value < 0:
                        raise OrderCompletionError("insufficient_stock")
                    if value >= Decimal("100000000"):
                        raise OrderCompletionError("balance_out_of_range")
                    quantities[ingredient_id] = value.quantize(Decimal("0.0001"))
            new_movements = []
            for ingredient_id, (delta, unit) in deltas.items():
                movement_id = insert_completion_movement(
                    session, restaurant_id=restaurant_id, operation_id=operation["id"],
                    ingredient_id=ingredient_id, quantity_delta=delta, unit=unit, is_opening=False,
                )
                update_completion_balance(session, balances[ingredient_id]["id"], quantities[ingredient_id])
                new_movements.append(OrderCompletionMovement(
                    movement_id=movement_id, ingredient_id=ingredient_id,
                    quantity_delta=delta, unit=unit,
                ))
            completed_at = mark_order_completed(session, request.order_id)
            for ingredient_id in ingredient_ids:
                _reconciled_completion_stock(session, restaurant_id, ingredient_id)
            movements = tuple(new_movements)
        else:
            completed_at = saved_order.completed_at
        result = OrderCompletionResult(
            restaurant_id=restaurant_id, order_id=request.order_id, operation_id=operation["id"],
            completed_at=completed_at, created_at=operation["created_at"], movements=movements,
        )
    return result


def record_order_completion(
    session: Session, restaurant_id: int, recorded_by_user_id: int,
    request: OrderCompletionRequest,
) -> OrderCompletionResult:
    """Run the atomic internal transaction and return credential-free errors.

    Database failures escape the owned transaction only after rollback. A caller
    may explicitly retry transient conflicts with the same key; no automatic
    retry or partial recovery occurs here.
    """
    try:
        return _record_order_completion(session, restaurant_id, recorded_by_user_id, request)
    except DBAPIError as error:
        code = (
            "transaction_retry_required"
            if getattr(error.orig, "sqlstate", None) in {"40P01", "40001", "55P03"}
            else "database_error"
        )
        raise OrderCompletionError(code) from None
