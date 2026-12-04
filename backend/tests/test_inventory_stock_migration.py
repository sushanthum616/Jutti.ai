"""Offline migration checks: no engine, credentials or database connection."""

from io import StringIO
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations, ops
from alembic.script import ScriptDirectory
from sqlalchemy.dialects import postgresql

from app.models import Base


BACKEND = Path(__file__).resolve().parents[1]
REVISION = "0278b1d6bd85"
PARENT = "21719c1643d3"
CURRENT_HEAD = "c82d9f1a640e"


def scripts():
    return ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini")))


def capture_revision(revision, direction, monkeypatch):
    """Collect real Alembic operations while compiling their PostgreSQL SQL."""
    output = StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output},
    )
    operations = []
    original = Operations.invoke

    def record(self, operation):
        operations.append(operation)
        return original(self, operation)

    with monkeypatch.context() as patch:
        patch.setattr(Operations, "invoke", record)
        with Operations.context(context):
            getattr(scripts().get_revision(revision).module, direction)()
    return operations, output.getvalue()


def table_signature(table):
    dialect = postgresql.dialect()
    return {
        "columns": [
            (c.name, str(c.type.compile(dialect=dialect)), c.nullable,
             str(c.server_default.arg) if c.server_default is not None else None)
            for c in table.columns
        ],
        "primary_key": tuple(table.primary_key.columns.keys()),
        "unique": {
            (c.name, tuple(c.columns.keys())) for c in table.constraints
            if isinstance(c, sa.UniqueConstraint)
        },
        "checks": {
            (c.name, str(c.sqltext)) for c in table.constraints
            if isinstance(c, sa.CheckConstraint)
        },
        "foreign_keys": {
            (c.name, tuple(e.parent.name for e in c.elements),
             tuple(e.target_fullname for e in c.elements), c.ondelete, c.onupdate)
            for c in table.foreign_key_constraints
        },
    }


def test_revision_has_the_initial_schema_as_parent():
    script = scripts()
    assert script.get_heads() == [CURRENT_HEAD]
    assert script.get_revision(CURRENT_HEAD).down_revision == "54e79c2ab610"
    assert script.get_revision("54e79c2ab610").down_revision == "9eaf31c8d742"
    assert script.get_revision("9eaf31c8d742").down_revision == "66026180a7bf"
    assert script.get_revision("66026180a7bf").down_revision == "b73e96a4812f"
    assert script.get_revision("b73e96a4812f").down_revision == "aa0c724df803"
    assert script.get_revision("aa0c724df803").down_revision == REVISION
    assert script.get_revision(REVISION).down_revision == PARENT
    assert script.get_revision(PARENT).down_revision is None


def test_upgrade_is_additive_and_dependency_ordered(monkeypatch):
    operations, sql = capture_revision(REVISION, "upgrade", monkeypatch)
    assert [type(operation) for operation in operations] == [
        ops.CreateUniqueConstraintOp, ops.CreateUniqueConstraintOp,
        ops.CreateUniqueConstraintOp, ops.CreateTableOp, ops.CreateIndexOp,
        ops.CreateTableOp, ops.CreateIndexOp,
    ]
    assert [operation.table_name for operation in operations] == [
        "users", "orders", "ingredients", "inventory_operations",
        "inventory_operations", "inventory_movements", "inventory_movements",
    ]
    statements = [statement.strip() for statement in sql.split(";") if statement.strip()]
    assert all(statement.startswith(("ALTER TABLE ", "CREATE TABLE ", "CREATE UNIQUE INDEX "))
               for statement in statements)
    assert "NUMERIC(12, 4)" in sql
    assert "TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL" in sql
    assert "idempotency_key UUID NOT NULL" in sql


def test_full_migration_chain_tables_and_supporting_keys_match_current_models(monkeypatch):
    initial, _ = capture_revision(PARENT, "upgrade", monkeypatch)
    stock_changes, _ = capture_revision(REVISION, "upgrade", monkeypatch)
    cancellation_changes, _ = capture_revision("aa0c724df803", "upgrade", monkeypatch)
    identity_changes, _ = capture_revision("b73e96a4812f", "upgrade", monkeypatch)
    threshold_changes, _ = capture_revision("66026180a7bf", "upgrade", monkeypatch)
    evidence_changes, _ = capture_revision("9eaf31c8d742", "upgrade", monkeypatch)
    update_changes, _ = capture_revision("54e79c2ab610", "upgrade", monkeypatch)
    verification_changes, _ = capture_revision(CURRENT_HEAD, "upgrade", monkeypatch)
    changes = stock_changes + cancellation_changes + identity_changes + threshold_changes + evidence_changes + update_changes + verification_changes
    tables = {operation.table_name: operation.to_table() for operation in initial}
    for operation in changes:
        if isinstance(operation, ops.CreateTableOp):
            tables[operation.table_name] = operation.to_table()
        elif isinstance(operation, ops.CreateUniqueConstraintOp):
            tables[operation.table_name].append_constraint(sa.UniqueConstraint(
                *operation.columns, name=operation.constraint_name,
            ))
        elif isinstance(operation, ops.AddColumnOp):
            tables[operation.table_name].append_column(operation.column._copy())
        elif isinstance(operation, ops.AlterColumnOp):
            column = tables[operation.table_name].c[operation.column_name]
            if operation.modify_server_default is not False:
                column.server_default = sa.DefaultClause(operation.modify_server_default) if operation.modify_server_default is not None else None
        elif isinstance(operation, ops.DropConstraintOp):
            table = tables[operation.table_name]
            constraint = next(c for c in table.constraints if c.name == operation.constraint_name)
            table.constraints.remove(constraint)
        elif isinstance(operation, ops.CreateCheckConstraintOp):
            tables[operation.table_name].append_constraint(sa.CheckConstraint(operation.condition, name=operation.constraint_name))
    assert set(tables) == set(Base.metadata.tables)
    for name, table in tables.items():
        assert table_signature(table) == table_signature(Base.metadata.tables[name]), name


def test_partial_unique_indexes_match_metadata(monkeypatch):
    changes, _ = capture_revision(REVISION, "upgrade", monkeypatch)
    indexes = [operation for operation in changes if isinstance(operation, ops.CreateIndexOp)]
    assert len(indexes) == 2
    for operation in indexes:
        expected = next(
            index for index in Base.metadata.tables[operation.table_name].indexes
            if index.name == operation.index_name
        )
        assert operation.unique is expected.unique is True
        assert list(operation.columns) == list(expected.columns.keys())
        assert str(operation.kw["postgresql_where"]) == str(expected.dialect_options["postgresql"]["where"])


def test_downgrade_removes_only_new_objects_in_reverse_dependency_order(monkeypatch):
    operations, _ = capture_revision(REVISION, "downgrade", monkeypatch)
    assert [type(operation) for operation in operations] == [
        ops.DropIndexOp, ops.DropTableOp, ops.DropIndexOp, ops.DropTableOp,
        ops.DropConstraintOp, ops.DropConstraintOp, ops.DropConstraintOp,
    ]
    assert [operation.table_name for operation in operations] == [
        "inventory_movements", "inventory_movements", "inventory_operations",
        "inventory_operations", "ingredients", "orders", "users",
    ]
    assert [operation.constraint_name for operation in operations[-3:]] == [
        "uq_ingredients_restaurant_id_id", "uq_orders_restaurant_id_id", "uq_users_restaurant_id_id",
    ]


@pytest.mark.parametrize("direction", ["upgrade", "downgrade"])
def test_alembic_environment_renders_sql_without_connecting(monkeypatch, direction):
    from app.core.config import get_settings

    def no_engine(*args, **kwargs):
        pytest.fail("Offline migration must not create an engine")

    monkeypatch.setattr(sa, "create_engine", no_engine)
    # A synthetic URL selects the dialect; no database or credentials are used.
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
    assert "COMMIT;" in sql
    assert "alembic_version" in sql
    assert REVISION in sql and PARENT in sql
    if direction == "upgrade":
        for name in Base.metadata.tables:
            assert f"CREATE TABLE {name} (" in sql
    else:
        assert "DROP TABLE inventory_movements;" in sql
        assert "DROP TABLE inventory_operations;" in sql
        assert "DROP TABLE inventory;" not in sql
