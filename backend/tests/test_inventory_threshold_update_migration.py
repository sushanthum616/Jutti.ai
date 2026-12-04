"""Offline update-foundation DDL, preservation and downgrade safety contracts."""
import re

import sqlalchemy as sa
from alembic.operations import ops

from app.models import Base
from test_inventory_stock_migration import capture_revision, table_signature
from test_inventory_threshold_migration import scripts

REVISION = "54e79c2ab610"
PARENT = "9eaf31c8d742"
OWNED = {"inventory_thresholds", "inventory_threshold_commands", "inventory_threshold_configuration_events"}


def capture(direction, monkeypatch):
    return capture_revision(REVISION, direction, monkeypatch)


def replay(tables, operations):
    """Replay additive/removal operations to verify upgrade/downgrade signatures."""
    for operation in operations:
        if isinstance(operation, ops.CreateTableOp):
            tables[operation.table_name] = operation.to_table()
        elif isinstance(operation, ops.CreateUniqueConstraintOp):
            tables[operation.table_name].append_constraint(sa.UniqueConstraint(*operation.columns, name=operation.constraint_name))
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
        elif isinstance(operation, ops.DropColumnOp):
            table = tables[operation.table_name]
            table._columns.remove(table.c[operation.column_name])


def legacy_tables(monkeypatch):
    tables = {}
    for revision in reversed(list(scripts().walk_revisions(base="base", head=PARENT))):
        operations, _ = capture_revision(revision.revision, "upgrade", monkeypatch)
        replay(tables, operations)
    return tables


def test_new_revision_is_only_head_and_has_approved_parent():
    script = scripts()
    assert script.get_heads() == ["c82d9f1a640e"]
    assert script.get_revision("c82d9f1a640e").down_revision == REVISION
    revision = script.get_revision(REVISION)
    assert revision.down_revision == PARENT
    assert revision.dependencies is None and revision.branch_labels == set()


def test_upgrade_keeps_legacy_events_without_mutating_evidence(monkeypatch):
    operations, sql = capture("upgrade", monkeypatch)
    assert all(getattr(operation, "table_name", None) in OWNED
               for operation in operations if not isinstance(operation, ops.ExecuteSQLOp))
    assert not any(isinstance(operation, (ops.CreateTableOp, ops.DropTableOp)) for operation in operations)
    assert re.search(r"(?im)^\s*(?:UPDATE|INSERT|DELETE|TRUNCATE|GRANT)\b", sql) is None
    assert "DISABLE TRIGGER" not in sql and "DROP TRIGGER" not in sql
    add = next(operation for operation in operations if isinstance(operation, ops.AddColumnOp)
               and operation.column.name == "evidence_version")
    alter = next(operation for operation in operations if isinstance(operation, ops.AlterColumnOp))
    assert str(add.column.server_default.arg) == "1" and add.column.nullable is False
    assert alter.column_name == "evidence_version" and str(alter.modify_server_default) == "2"
    assert operations.index(add) < operations.index(alter)
    assert "ADD COLUMN evidence_version INTEGER DEFAULT 1 NOT NULL" in sql
    assert "ALTER COLUMN evidence_version SET DEFAULT 2" in sql
    assert "CREATE TRIGGER trg_threshold_events_insert_guard BEFORE INSERT" in sql
    assert "SECURITY DEFINER" not in sql


def test_insert_guard_checks_exact_command_evidence_and_preserves_fk_errors(monkeypatch):
    _, sql = capture("upgrade", monkeypatch)
    function = sql.split("CREATE FUNCTION public.validate_threshold_configuration_event()", 1)[1]
    assert "NEW.evidence_version IS DISTINCT FROM 2" in function
    assert "NEW.new_quantity IS DISTINCT FROM command_row.threshold_quantity" in function
    assert "NEW.new_unit IS DISTINCT FROM command_row.unit" in function
    assert "NEW.outcome NOT IN ('created', 'unchanged')" in function
    assert "NEW.outcome NOT IN ('updated', 'unchanged')" in function
    assert "NEW.threshold_id IS DISTINCT FROM command_row.expected_threshold_id" in function
    assert "NEW.previous_revision IS DISTINCT FROM command_row.expected_revision" in function
    assert "ERRCODE = '23514', CONSTRAINT = 'ck_threshold_events_command_evidence'" in function
    assert function.index("IF NOT FOUND THEN") < function.index("NEW.evidence_version IS DISTINCT FROM 2")
    assert function.count("IF NOT FOUND THEN") == 2
    assert function.count("RETURN NEW;") == 1  # Only after all evidence is validated.
    assert "ERRCODE = '23503', CONSTRAINT = 'fk_threshold_events_command_snapshot'" in function
    assert "ERRCODE = '23503', CONSTRAINT = 'fk_threshold_events_scope_policy'" in function
    for binding in ("restaurant_id = NEW.restaurant_id", "recorded_by_user_id = NEW.recorded_by_user_id",
                    "requested_ingredient_id = NEW.ingredient_id", "ingredient_id = NEW.ingredient_id"):
        assert binding in function
    assert not re.search(r"(?im)^\s*(?:UPDATE|INSERT|DELETE)\b", function)


def test_upgrade_and_allowed_downgrade_restore_exact_legacy_schema(monkeypatch):
    tables = legacy_tables(monkeypatch)
    before = {name: table_signature(table) for name, table in tables.items()}
    up, _ = capture("upgrade", monkeypatch)
    replay(tables, up)
    # This test replays the historical threshold revision, before onboarding.
    legacy_names = set(Base.metadata.tables) - {
        "restaurant_verification_requests", "restaurant_verification_reviews",
    }
    assert set(tables) == legacy_names and len(tables) == 17
    for name, table in tables.items():
        assert table_signature(table) == table_signature(Base.metadata.tables[name]), name
    down, _ = capture("downgrade", monkeypatch)
    replay(tables, down)
    assert {name: table_signature(table) for name, table in tables.items()} == before


def test_downgrade_locks_before_refusing_any_new_intent_or_evidence(monkeypatch):
    operations, sql = capture("downgrade", monkeypatch)
    assert isinstance(operations[0], ops.ExecuteSQLOp) and isinstance(operations[1], ops.ExecuteSQLOp)
    lock = "LOCK TABLE inventory_threshold_commands, inventory_threshold_configuration_events, inventory_thresholds IN ACCESS EXCLUSIVE MODE"
    assert sql.lstrip().startswith(lock)
    refusal = str(operations[1].sqltext)
    assert "inventory_threshold_commands WHERE kind = 'threshold_update'" in refusal
    assert "inventory_threshold_configuration_events WHERE evidence_version = 2" in refusal
    assert "inventory_thresholds WHERE revision <> 1" in refusal
    assert "ERRCODE = '55000'" in refusal
    assert "outcome" not in refusal  # An admitted update without success still blocks downgrade.
    assert sql.index(lock) < sql.index("RAISE EXCEPTION") < sql.index("DROP TRIGGER")
    assert "DROP TRIGGER trg_threshold_events_insert_guard" in sql
    assert "DROP FUNCTION public.validate_threshold_configuration_event()" in sql
    assert "trg_threshold_events_immutable" not in sql and "trg_threshold_commands_immutable" not in sql
    assert "reject_threshold_evidence_mutation" not in sql
    assert "DROP TABLE" not in sql and "CASCADE" not in sql
