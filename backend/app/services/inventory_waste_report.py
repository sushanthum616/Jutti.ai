"""Gross original waste evidence from one complete, validated read snapshot."""

from decimal import Context, Decimal, Inexact, localcontext
from zoneinfo import ZoneInfo
from pydantic import BaseModel, TypeAdapter
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from app.repositories.inventory_reconciliation import load_inventory_reconciliation
from app.repositories.inventory_waste_report import load_waste_report_restaurant
from app.schemas.ingredient import IngredientIdentifier
from app.schemas.inventory_movement_history import HistoryTimestamp
from app.schemas.inventory_waste_report import InventoryWasteReportQuery, InventoryWasteReportRead
from app.schemas.restaurant import RestaurantTimezone
from app.services.inventory_movement_history import build_inventory_movement_history


class InventoryWasteReportError(Exception):
    """Safe error code without stored evidence or SQL."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _validate_period(period):
    # Read raw fields including bypassed/mutated instances and extra keys.
    if isinstance(period, BaseModel):
        raw = dict(vars(period))
        raw.update(period.model_extra or {})
    else:
        raw = period
    return InventoryWasteReportQuery.model_validate(raw)


def build_inventory_waste_report(
    restaurant_id, restaurant_mapping, period, ingredient, balances, movements, operations,
) -> InventoryWasteReportRead:
    """Validate complete history before selecting original local-date evidence."""
    restaurant_id = TypeAdapter(IngredientIdentifier).validate_python(restaurant_id)
    period = _validate_period(period)
    if restaurant_mapping is None:
        raise InventoryWasteReportError("ingredient_not_found")
    stored_id = TypeAdapter(IngredientIdentifier).validate_python(restaurant_mapping["id"])
    if stored_id != restaurant_id:
        raise InventoryWasteReportError("restaurant_scope_inconsistent")
    zone_name = TypeAdapter(RestaurantTimezone).validate_python(restaurant_mapping["timezone"])
    zone = ZoneInfo(zone_name)
    history = build_inventory_movement_history(restaurant_id, ingredient, balances, movements, operations)
    initialized = history.reconciliation.status in {"reconciled", "discrepancy"}
    parents = {row["id"]: row for row in operations}
    qualifying = set()
    gross = Decimal("0") if initialized else None
    with localcontext(Context(prec=40)) as arithmetic:
        arithmetic.traps[Inexact] = True
        for movement in movements:
            parent = parents[movement["operation_id"]]
            if parent["kind"] != "waste":
                continue
            timestamp = TypeAdapter(HistoryTimestamp).validate_python(parent["created_at"])
            local_date = timestamp.astimezone(zone).date()
            if period.start_date <= local_date <= period.end_date:
                qualifying.add(parent["id"])
                gross += -movement["quantity_delta"]
    reversed_ids = {parent["reverses_operation_id"] for parent in operations if parent["kind"] == "reversal"}
    opening_id = history.reconciliation.opening_operation_id
    return InventoryWasteReportRead(
        restaurant_id=history.restaurant_id, ingredient_id=history.ingredient_id,
        name=history.name, unit=history.unit, is_active=history.is_active,
        start_date=period.start_date, end_date=period.end_date, timezone=zone_name,
        calculation_basis="recorded_gross_waste_before_corrections",
        gross_recorded_waste_quantity=gross, qualifying_waste_operation_count=len(qualifying),
        reversed_qualifying_waste_count=len(qualifying & reversed_ids),
        coverage="recorded_entries_only" if initialized else "ledger_unavailable",
        opening_recorded_at=parents[opening_id]["created_at"] if initialized else None,
        reconciliation=history.reconciliation,
    )


def get_inventory_waste_report(
    session: Session, restaurant_id: int, ingredient_id: int, period: InventoryWasteReportQuery,
) -> InventoryWasteReportRead:
    """Own only a fresh PostgreSQL transaction; materialize before rollback."""
    identifier = TypeAdapter(IngredientIdentifier)
    restaurant_id = identifier.validate_python(restaurant_id)
    ingredient_id = identifier.validate_python(ingredient_id)
    period = _validate_period(period)
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise InventoryWasteReportError("fresh_session_required")
    bind = session.get_bind()
    if not isinstance(bind, Engine) or bind.dialect.name != "postgresql":
        raise InventoryWasteReportError("postgresql_engine_required")
    try:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        session.execute(text("SET TRANSACTION READ ONLY"))
        with session.no_autoflush:
            restaurant = load_waste_report_restaurant(session, restaurant_id)
            if restaurant is None:
                raise InventoryWasteReportError("ingredient_not_found")
            rows = load_inventory_reconciliation(session, ingredient_id)
            return build_inventory_waste_report(restaurant_id, restaurant, period, *rows)
    finally:
        session.rollback()
