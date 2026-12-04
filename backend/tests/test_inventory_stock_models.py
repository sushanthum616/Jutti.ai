"""Metadata/DDL checks only: no engine, migration execution or database connection."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint, inspect
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateIndex, CreateTable

from app.models import (
    Base, Ingredient, Inventory, InventoryMovement, InventoryOperation, Order, User,
)


def unique_columns(table):
    return {
        tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def foreign_keys(table):
    return {
        tuple(element.parent.name for element in fk.elements):
        tuple(element.target_fullname for element in fk.elements)
        for fk in table.foreign_key_constraints
    }


def checks(table):
    return {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints if isinstance(constraint, CheckConstraint)
    }


def test_all_nineteen_models_register_and_configure_without_relationships():
    configure_mappers()
    assert set(Base.metadata.tables) == {
        "restaurants", "users", "menu_items", "ingredients", "recipe_items",
        "inventory", "orders", "order_items", "expenses",
        "inventory_operations", "inventory_movements", "order_cancellations",
        "user_identity_links", "user_identity_events", "inventory_thresholds",
        "restaurant_verification_requests", "restaurant_verification_reviews",
        "inventory_threshold_commands", "inventory_threshold_configuration_events",
    }
    for model in [InventoryOperation, InventoryMovement]:
        assert model.__table__.metadata is Base.metadata
        assert not inspect(model).relationships
        assert [c.name for c in model.__table__.primary_key] == ["id"]


def test_operation_fields_types_and_nullability():
    table = InventoryOperation.__table__
    assert set(table.c.keys()) == {
        "id", "restaurant_id", "kind", "idempotency_key", "request_fingerprint",
        "recorded_by_user_id", "order_id", "reverses_operation_id", "reason", "created_at",
    }
    assert {c.name for c in table.c if c.nullable} == {"order_id", "reverses_operation_id"}
    assert table.c.idempotency_key.type.python_type is UUID
    assert table.c.idempotency_key.type.as_uuid
    assert table.c.idempotency_key.default is table.c.idempotency_key.server_default is None
    assert table.c.kind.type.length == 32
    assert table.c.request_fingerprint.type.length == 64
    assert table.c.reason.type.length == 500
    assert table.c.created_at.type.python_type is datetime
    assert table.c.created_at.type.timezone
    assert str(table.c.created_at.server_default.arg) == "now()"
    assert table.c.created_at.onupdate is None


def test_movement_fields_types_and_no_implicit_opening_default():
    table = InventoryMovement.__table__
    assert set(table.c.keys()) == {
        "id", "restaurant_id", "operation_id", "ingredient_id",
        "quantity_delta", "unit", "is_opening",
    }
    assert all(not column.nullable for column in table.c)
    assert table.c.quantity_delta.type.python_type is Decimal
    assert (table.c.quantity_delta.type.precision, table.c.quantity_delta.type.scale) == (12, 4)
    assert table.c.quantity_delta.default is table.c.quantity_delta.server_default is None
    assert table.c.unit.type.length == 50
    assert table.c.is_opening.type.python_type is bool
    assert table.c.is_opening.default is table.c.is_opening.server_default is None


def test_operation_references_are_scoped_and_restrict_deletion():
    table = InventoryOperation.__table__
    assert foreign_keys(table) == {
        ("restaurant_id",): ("restaurants.id",),
        ("restaurant_id", "recorded_by_user_id"): ("users.restaurant_id", "users.id"),
        ("restaurant_id", "order_id"): ("orders.restaurant_id", "orders.id"),
        ("restaurant_id", "reverses_operation_id"): (
            "inventory_operations.restaurant_id", "inventory_operations.id",
        ),
    }
    assert all(fk.ondelete == "RESTRICT" for fk in table.foreign_key_constraints)
    assert ("restaurant_id", "idempotency_key") in unique_columns(table)
    # PostgreSQL's default NULL-distinct behavior permits unrelated non-reversals.
    assert ("restaurant_id", "reverses_operation_id") in unique_columns(table)


def test_movements_require_scoped_operation_ingredient_and_existing_balance():
    table = InventoryMovement.__table__
    pairs = {
        (tuple(e.parent.name for e in fk.elements), tuple(e.target_fullname for e in fk.elements))
        for fk in table.foreign_key_constraints
    }
    assert pairs == {
        (("restaurant_id",), ("restaurants.id",)),
        (("restaurant_id", "operation_id"), ("inventory_operations.restaurant_id", "inventory_operations.id")),
        (("restaurant_id", "ingredient_id"), ("ingredients.restaurant_id", "ingredients.id")),
        (("restaurant_id", "ingredient_id"), ("inventory.restaurant_id", "inventory.ingredient_id")),
    }
    assert all(fk.ondelete == "RESTRICT" for fk in table.foreign_key_constraints)
    assert ("restaurant_id", "operation_id", "ingredient_id") in unique_columns(table)


@pytest.mark.parametrize("model", [InventoryOperation, InventoryMovement])
def test_each_compound_foreign_key_has_a_matching_unique_parent_key(model):
    for fk in model.__table__.foreign_key_constraints:
        columns = [element.column for element in fk.elements]
        parent = columns[0].table
        assert all(column.table is parent for column in columns)
        names = tuple(column.name for column in columns)
        candidates = unique_columns(parent) | {tuple(c.name for c in parent.primary_key)}
        assert names in candidates
        if len(columns) > 1:
            assert fk.name
            assert names[0] == "restaurant_id"


def test_supporting_keys_preserve_existing_user_and_inventory_uniqueness():
    for model in [User, Order, Ingredient, InventoryOperation]:
        assert ("restaurant_id", "id") in unique_columns(model.__table__)
    assert ("restaurant_id", "email") in unique_columns(User.__table__)
    assert ("restaurant_id", "ingredient_id") in unique_columns(Inventory.__table__)
    assert "ck_inventory_quantity_on_hand_nonnegative" in checks(Inventory.__table__)
    assert "ck_orders_status" in checks(Order.__table__)
    assert "ck_ingredients_unit_cost_nonnegative" in checks(Ingredient.__table__)


@pytest.mark.parametrize("model,name,columns,predicate", [
    (InventoryOperation, "uq_inventory_operations_order_consumption",
     ["restaurant_id", "order_id"], "kind = 'order_consumption'"),
    (InventoryMovement, "uq_inventory_movements_opening",
     ["restaurant_id", "ingredient_id"], "is_opening"),
])
def test_partial_unique_indexes_do_not_constrain_unrelated_operations(model, name, columns, predicate):
    index = next(index for index in model.__table__.indexes if index.name == name)
    assert index.unique
    assert [column.name for column in index.columns] == columns
    assert str(index.dialect_options["postgresql"]["where"]) == predicate
    sql = str(CreateIndex(index).compile(dialect=postgresql.dialect()))
    assert sql.startswith("CREATE UNIQUE INDEX")
    assert sql.endswith("WHERE " + predicate)


def test_operation_checks_cover_kind_fingerprint_reason_and_optional_references():
    actual = checks(InventoryOperation.__table__)
    assert actual["ck_inventory_operations_kind"] == (
        "kind IN ('opening', 'receipt', 'adjustment', 'waste', 'order_consumption', 'reversal')"
    )
    assert actual["ck_inventory_operations_fingerprint"] == "request_fingerprint ~ '^[0-9a-f]{64}$'"
    assert actual["ck_inventory_operations_reason"] == "reason ~ '[^[:space:]]'"
    assert actual["ck_inventory_operations_reversal_reference"] == (
        "(kind = 'reversal' AND reverses_operation_id IS NOT NULL) OR "
        "(kind <> 'reversal' AND reverses_operation_id IS NULL)"
    )
    assert actual["ck_inventory_operations_not_self_reversal"] == (
        "reverses_operation_id IS NULL OR reverses_operation_id <> id"
    )
    assert actual["ck_inventory_operations_order_reference"] == (
        "(kind = 'order_consumption' AND order_id IS NOT NULL) OR "
        "kind = 'reversal' OR "
        "(kind NOT IN ('order_consumption', 'reversal') AND order_id IS NULL)"
    )


def test_movement_checks_allow_zero_opening_but_not_zero_changes():
    actual = checks(InventoryMovement.__table__)
    assert actual["ck_inventory_movements_opening_delta"] == (
        "(is_opening AND quantity_delta >= 0) OR (NOT is_opening AND quantity_delta <> 0)"
    )
    assert actual["ck_inventory_movements_delta_range"] == (
        "quantity_delta > -100000000 AND quantity_delta < 100000000"
    )
    assert actual["ck_inventory_movements_unit"] == "unit ~ '[^[:space:]]'"


def test_all_postgresql_ddl_compiles_in_dependency_order_without_execution():
    tables = list(Base.metadata.sorted_tables)
    positions = {table.name: index for index, table in enumerate(tables)}
    for table in tables:
        ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))
        assert ddl.startswith("\nCREATE TABLE ")
        for constraint in table.constraints:
            if constraint.name:
                assert len(constraint.name.encode()) <= 63
        for fk in table.foreign_key_constraints:
            if fk.referred_table is not table:
                assert positions[fk.referred_table.name] < positions[table.name]
        for index in table.indexes:
            assert len(index.name.encode()) <= 63
            assert str(CreateIndex(index).compile(dialect=postgresql.dialect()))
    operation_sql = str(CreateTable(InventoryOperation.__table__).compile(dialect=postgresql.dialect()))
    movement_sql = str(CreateTable(InventoryMovement.__table__).compile(dialect=postgresql.dialect()))
    assert "idempotency_key UUID NOT NULL" in operation_sql
    assert "TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL" in operation_sql
    assert "quantity_delta NUMERIC(12, 4) NOT NULL" in movement_sql
    assert "ON DELETE CASCADE" not in operation_sql + movement_sql
