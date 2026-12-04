"""Frozen offline migration contract: no database or autogeneration connection."""
from io import StringIO
from pathlib import Path
import re

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations, ops
from alembic.script import ScriptDirectory
from sqlalchemy.dialects import postgresql

from app.models import Base, InventoryThreshold

BACKEND = Path(__file__).resolve().parents[1]
REVISION = "66026180a7bf"
PARENT = "b73e96a4812f"


def scripts():
    return ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini")))


def capture(direction, monkeypatch):
    output = StringIO()
    context = MigrationContext.configure(dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output})
    captured = []
    original = Operations.invoke

    def record(self, operation):
        captured.append(operation)
        return original(self, operation)

    with monkeypatch.context() as patch:
        patch.setattr(Operations, "invoke", record)
        with Operations.context(context):
            getattr(scripts().get_revision(REVISION).module, direction)()
    return captured, output.getvalue()


def signature(table):
    dialect = postgresql.dialect()
    return {
        "columns": [(c.name, str(c.type.compile(dialect=dialect)), c.nullable,
                     str(c.server_default.arg) if c.server_default is not None else None,
                     c.default, c.onupdate, c.server_onupdate) for c in table.columns],
        "primary_key": tuple(table.primary_key.columns.keys()),
        "unique": {(c.name, tuple(c.columns.keys())) for c in table.constraints if isinstance(c, sa.UniqueConstraint)},
        "checks": {(c.name, str(c.sqltext)) for c in table.constraints if isinstance(c, sa.CheckConstraint)},
        "foreign_keys": {(c.name, tuple(e.parent.name for e in c.elements), tuple(e.target_fullname for e in c.elements),
                          c.ondelete, c.onupdate) for c in table.foreign_key_constraints},
    }


def historical_threshold_signature():
    """The original revision is frozen even when the live model grows."""
    return {
        "columns": [(name, typ, False, None, None, None, None) for name, typ in [
            ("id", "INTEGER"), ("restaurant_id", "INTEGER"), ("ingredient_id", "INTEGER"),
            ("threshold_quantity", "NUMERIC(12, 4)"), ("unit", "VARCHAR(50)"),
        ]],
        "primary_key": ("id",),
        "unique": {("uq_inventory_thresholds_restaurant_ingredient", ("restaurant_id", "ingredient_id"))},
        "checks": {
            ("ck_inventory_thresholds_quantity_range", "threshold_quantity >= 0 AND threshold_quantity < 100000000"),
            ("ck_inventory_thresholds_unit", "unit ~ '[^[:space:]]'"),
        },
        "foreign_keys": {
            (None, ("restaurant_id",), ("restaurants.id",), "RESTRICT", None),
            ("fk_inventory_thresholds_restaurant_ingredient", ("restaurant_id", "ingredient_id"),
             ("ingredients.restaurant_id", "ingredients.id"), "RESTRICT", None),
        },
    }


def test_threshold_is_only_head_in_existing_linear_chain():
    script = scripts()
    assert script.get_heads() == ["c82d9f1a640e"]
    assert script.get_revision("c82d9f1a640e").down_revision == "54e79c2ab610"
    assert script.get_revision("54e79c2ab610").down_revision == "9eaf31c8d742"
    assert script.get_revision("9eaf31c8d742").down_revision == REVISION
    revision = script.get_revision(REVISION)
    assert revision.down_revision == PARENT
    assert revision.dependencies is None and revision.branch_labels == set()
    assert [r.revision for r in script.walk_revisions()] == [
        "c82d9f1a640e", "54e79c2ab610", "9eaf31c8d742", REVISION, PARENT, "aa0c724df803", "0278b1d6bd85", "21719c1643d3",
    ]


def test_upgrade_creates_only_thresholds_without_existing_table_changes(monkeypatch):
    operations, sql = capture("upgrade", monkeypatch)
    assert len(operations) == 1 and isinstance(operations[0], ops.CreateTableOp)
    assert operations[0].table_name == "inventory_thresholds"
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    assert len(statements) == 1 and statements[0].startswith("CREATE TABLE inventory_thresholds (")
    assert re.search(r"(?im)^\s*(?:ALTER|UPDATE|INSERT|DELETE|GRANT|CREATE TRIGGER)\b", sql) is None


def test_frozen_migration_matches_model_exactly(monkeypatch):
    operations, _ = capture("upgrade", monkeypatch)
    table = operations[0].to_table()
    expected = historical_threshold_signature()
    assert signature(table) == expected
    assert not table.indexes


def test_downgrade_only_discards_threshold_configuration(monkeypatch):
    operations, sql = capture("downgrade", monkeypatch)
    assert len(operations) == 1 and isinstance(operations[0], ops.DropTableOp)
    assert operations[0].table_name == "inventory_thresholds"
    assert sql.strip() == "DROP TABLE inventory_thresholds;"


@pytest.mark.parametrize("direction", ["upgrade", "downgrade"])
def test_full_offline_alembic_environment_never_opens_engine(monkeypatch, direction):
    from app.core.config import get_settings

    def forbidden(*args, **kwargs):
        pytest.fail("Offline migration must not create an engine")

    monkeypatch.setattr(sa, "create_engine", forbidden)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/offline_only")
    get_settings.cache_clear()
    output = StringIO()
    config = Config(str(BACKEND / "alembic.ini"), output_buffer=output)
    try:
        if direction == "upgrade":
            command.upgrade(config, "head", sql=True)
        else:
            command.downgrade(config, f"{REVISION}:{PARENT}", sql=True)
    finally:
        get_settings.cache_clear()
    sql = output.getvalue()
    assert "COMMIT;" in sql and REVISION in sql and PARENT in sql
    if direction == "upgrade":
        for name in Base.metadata.tables:
            assert f"CREATE TABLE {name} (" in sql
        assert sql.count("CREATE TABLE ") == 20  # 19 application tables plus Alembic.
    else:
        assert "DROP TABLE inventory_thresholds;" in sql
        assert sql.count("DROP TABLE ") == 1
