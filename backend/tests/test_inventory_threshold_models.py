"""Metadata/DDL checks without any engine or database connection."""
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateTable

from app.models import Base, InventoryThreshold


def test_threshold_fields_are_required_exact_with_revision_default():
    table = InventoryThreshold.__table__
    assert list(table.c.keys()) == ["id", "restaurant_id", "ingredient_id", "threshold_quantity", "unit", "revision"]
    assert tuple(table.primary_key.columns.keys()) == ("id",)
    assert all(not c.nullable for c in table.c)
    assert all(c.default is c.server_default is c.onupdate is c.server_onupdate is None for c in table.c if c.name != "revision")
    assert str(table.c.revision.server_default.arg) == "1"
    assert all(isinstance(table.c[name].type, sa.Integer) for name in ("id", "restaurant_id", "ingredient_id", "revision"))
    assert table.c.threshold_quantity.type.python_type is Decimal
    assert (table.c.threshold_quantity.type.precision, table.c.threshold_quantity.type.scale) == (12, 4)
    assert isinstance(table.c.unit.type, sa.String) and table.c.unit.type.length == 50
    assert not table.indexes


def test_threshold_scoped_parent_and_uniqueness_do_not_require_stock():
    table = InventoryThreshold.__table__
    assert {(fk.name, tuple(e.parent.name for e in fk.elements), tuple(e.target_fullname for e in fk.elements), fk.ondelete)
            for fk in table.foreign_key_constraints} == {
        (None, ("restaurant_id",), ("restaurants.id",), "RESTRICT"),
        ("fk_inventory_thresholds_restaurant_ingredient", ("restaurant_id", "ingredient_id"),
         ("ingredients.restaurant_id", "ingredients.id"), "RESTRICT"),
    }
    assert {(c.name, tuple(c.columns.keys())) for c in table.constraints if isinstance(c, sa.UniqueConstraint)} == {
        ("uq_inventory_thresholds_restaurant_ingredient", ("restaurant_id", "ingredient_id")),
        ("uq_inventory_thresholds_scope_id", ("restaurant_id", "ingredient_id", "id")),
    }
    for fk in table.foreign_key_constraints:
        parent = fk.referred_table
        keys = {tuple(parent.primary_key.columns.keys())} | {
            tuple(c.columns.keys()) for c in parent.constraints if isinstance(c, sa.UniqueConstraint)
        }
        assert tuple(e.column.name for e in fk.elements) in keys
        assert parent.name in {"restaurants", "ingredients"}


def test_quantity_check_excludes_nan_and_unit_check_preserves_snapshots():
    checks = {c.name: str(c.sqltext) for c in InventoryThreshold.__table__.constraints if isinstance(c, sa.CheckConstraint)}
    assert checks == {
        "ck_inventory_thresholds_quantity_range": "threshold_quantity >= 0 AND threshold_quantity < 100000000",
        "ck_inventory_thresholds_unit": "unit ~ '[^[:space:]]'",
        "ck_inventory_thresholds_revision_positive": "revision > 0",
    }
    # No cross-table unit agreement, normalization, or authorization is claimed.
    assert len(InventoryThreshold.__table__.foreign_key_constraints) == 2


def test_registered_model_has_no_relationships_and_compiles_in_dependency_order():
    configure_mappers()
    assert Base.metadata.tables["inventory_thresholds"] is InventoryThreshold.__table__
    assert len(Base.metadata.tables) == 19
    assert not sa.inspect(InventoryThreshold).relationships
    tables = list(Base.metadata.sorted_tables)
    positions = {t.name: i for i, t in enumerate(tables)}
    for table in tables:
        ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))
        assert ddl.startswith("\nCREATE TABLE ")
        for fk in table.foreign_key_constraints:
            if fk.referred_table is not table:
                assert positions[fk.referred_table.name] < positions[table.name]
    ddl = str(CreateTable(InventoryThreshold.__table__).compile(dialect=postgresql.dialect()))
    assert "threshold_quantity NUMERIC(12, 4) NOT NULL" in ddl
    assert "revision INTEGER DEFAULT 1 NOT NULL" in ddl and "ON DELETE CASCADE" not in ddl
