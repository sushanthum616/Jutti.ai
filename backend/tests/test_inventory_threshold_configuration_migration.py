"""Additive threshold audit revision; all checks render SQL offline."""
from io import StringIO
import re

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations, ops

from app.models import Base, InventoryThresholdCommand, InventoryThresholdConfigurationEvent
from test_inventory_threshold_migration import BACKEND, scripts, signature

REVISION = "9eaf31c8d742"
PARENT = "66026180a7bf"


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


def historical_evidence_signatures():
    """Explicit original signatures; later columns must not rewrite history."""
    command = {
        "columns": [(name, typ, False, default, None, None, None) for name, typ, default in [
            ("id", "INTEGER", None), ("restaurant_id", "INTEGER", None),
            ("recorded_by_user_id", "INTEGER", None), ("requested_ingredient_id", "INTEGER", None),
            ("idempotency_key", "UUID", None), ("request_fingerprint", "VARCHAR(64)", None),
            ("version", "INTEGER", None), ("kind", "VARCHAR(32)", None),
            ("threshold_quantity", "NUMERIC(12, 4)", None), ("unit", "VARCHAR(50)", None),
            ("registered_at", "TIMESTAMP WITH TIME ZONE", "now()"),
        ]],
        "primary_key": ("id",),
        "unique": {
            ("uq_threshold_commands_scope_key", ("restaurant_id", "idempotency_key")),
            ("uq_threshold_commands_scope_snapshot", ("restaurant_id", "id", "recorded_by_user_id", "requested_ingredient_id")),
        },
        "checks": {
            ("ck_threshold_commands_ingredient_positive", "requested_ingredient_id > 0"),
            ("ck_threshold_commands_version", "version = 1"),
            ("ck_threshold_commands_kind", "kind = 'initial_configuration'"),
            ("ck_threshold_commands_fingerprint", "request_fingerprint ~ '^[0-9a-f]{64}$'"),
            ("ck_threshold_commands_quantity_range", "threshold_quantity >= 0 AND threshold_quantity < 100000000"),
            ("ck_threshold_commands_unit", "unit ~ '[^[:space:]]'"),
        },
        "foreign_keys": {
            (None, ("restaurant_id",), ("restaurants.id",), "RESTRICT", None),
            ("fk_threshold_commands_scope_user", ("restaurant_id", "recorded_by_user_id"), ("users.restaurant_id", "users.id"), "RESTRICT", None),
        },
    }
    event = {
        "columns": [(name, typ, nullable, default, None, None, None) for name, typ, nullable, default in [
            ("id", "INTEGER", False, None), ("restaurant_id", "INTEGER", False, None),
            ("command_id", "INTEGER", False, None), ("recorded_by_user_id", "INTEGER", False, None),
            ("ingredient_id", "INTEGER", False, None), ("threshold_id", "INTEGER", False, None),
            ("previous_quantity", "NUMERIC(12, 4)", True, None), ("previous_unit", "VARCHAR(50)", True, None),
            ("new_quantity", "NUMERIC(12, 4)", False, None), ("new_unit", "VARCHAR(50)", False, None),
            ("outcome", "VARCHAR(16)", False, None), ("configured_at", "TIMESTAMP WITH TIME ZONE", False, "now()"),
        ]],
        "primary_key": ("id",),
        "unique": {("uq_threshold_events_command", ("command_id",))},
        "checks": {
            ("ck_threshold_events_outcome", "outcome IN ('created', 'unchanged')"),
            ("ck_threshold_events_new_quantity_range", "new_quantity >= 0 AND new_quantity < 100000000"),
            ("ck_threshold_events_previous_quantity_range", "previous_quantity IS NULL OR (previous_quantity >= 0 AND previous_quantity < 100000000)"),
            ("ck_threshold_events_new_unit", "new_unit ~ '[^[:space:]]'"),
            ("ck_threshold_events_previous_unit", "previous_unit IS NULL OR previous_unit ~ '[^[:space:]]'"),
            ("ck_threshold_events_snapshot_outcome", "(outcome = 'created' AND previous_quantity IS NULL AND previous_unit IS NULL) OR (outcome = 'unchanged' AND previous_quantity IS NOT NULL AND previous_unit IS NOT NULL AND previous_quantity = new_quantity AND previous_unit = new_unit)"),
        },
        "foreign_keys": {
            (None, ("restaurant_id",), ("restaurants.id",), "RESTRICT", None),
            ("fk_threshold_events_scope_user", ("restaurant_id", "recorded_by_user_id"), ("users.restaurant_id", "users.id"), "RESTRICT", None),
            ("fk_threshold_events_scope_ingredient", ("restaurant_id", "ingredient_id"), ("ingredients.restaurant_id", "ingredients.id"), "RESTRICT", None),
            ("fk_threshold_events_scope_policy", ("restaurant_id", "ingredient_id", "threshold_id"), ("inventory_thresholds.restaurant_id", "inventory_thresholds.ingredient_id", "inventory_thresholds.id"), "RESTRICT", None),
            ("fk_threshold_events_command_snapshot", ("restaurant_id", "command_id", "recorded_by_user_id", "ingredient_id"), ("inventory_threshold_commands.restaurant_id", "inventory_threshold_commands.id", "inventory_threshold_commands.recorded_by_user_id", "inventory_threshold_commands.requested_ingredient_id"), "RESTRICT", None),
        },
    }
    return {"inventory_threshold_commands": command, "inventory_threshold_configuration_events": event}


def test_revision_is_only_linear_head():
    script = scripts()
    assert script.get_heads() == ["c82d9f1a640e"]
    assert script.get_revision("c82d9f1a640e").down_revision == "54e79c2ab610"
    assert script.get_revision("54e79c2ab610").down_revision == REVISION
    rev = script.get_revision(REVISION)
    assert rev.down_revision == PARENT and rev.dependencies is None and rev.branch_labels == set()


def test_additive_tables_exactly_match_models_and_support_policy_key(monkeypatch):
    operations, sql = capture("upgrade", monkeypatch)
    assert [type(o) for o in operations] == [ops.CreateUniqueConstraintOp, ops.CreateTableOp, ops.CreateTableOp, ops.ExecuteSQLOp, ops.ExecuteSQLOp, ops.ExecuteSQLOp]
    key = operations[0]
    assert key.table_name == "inventory_thresholds"
    assert key.constraint_name == "uq_inventory_thresholds_scope_id"
    assert key.columns == ["restaurant_id", "ingredient_id", "id"]
    expected = historical_evidence_signatures()
    for operation in operations[1:3]:
        assert signature(operation.to_table()) == expected[operation.table_name]
    assert re.search(r"(?im)^\s*(?:UPDATE|INSERT|DELETE|GRANT|TRUNCATE)\b", sql) is None
    assert sql.count("ALTER TABLE ") == 1 and sql.count("CREATE TABLE ") == 2


def test_row_immutability_has_sanitized_error_and_no_privilege_escalation(monkeypatch):
    _, sql = capture("upgrade", monkeypatch)
    assert "CREATE FUNCTION public.reject_threshold_evidence_mutation() RETURNS trigger" in sql
    assert "RAISE EXCEPTION 'Threshold evidence is immutable' USING ERRCODE = '55000'" in sql
    assert "SECURITY DEFINER" not in sql and "TRUNCATE" not in sql
    for trigger, table in [("trg_threshold_commands_immutable", "inventory_threshold_commands"), ("trg_threshold_events_immutable", "inventory_threshold_configuration_events")]:
        assert f"CREATE TRIGGER {trigger} BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION public.reject_threshold_evidence_mutation()" in sql


def test_downgrade_drops_only_owned_objects_in_dependency_order(monkeypatch):
    operations, sql = capture("downgrade", monkeypatch)
    assert [type(o) for o in operations] == [ops.ExecuteSQLOp, ops.ExecuteSQLOp, ops.DropTableOp, ops.DropTableOp, ops.ExecuteSQLOp, ops.DropConstraintOp]
    assert [o.table_name for o in operations[2:4]] == ["inventory_threshold_configuration_events", "inventory_threshold_commands"]
    assert operations[-1].constraint_name == "uq_inventory_thresholds_scope_id"
    assert operations[-1].table_name == "inventory_thresholds"
    assert "DROP FUNCTION public.reject_threshold_evidence_mutation()" in sql
    assert "CASCADE" not in sql and "DROP TABLE inventory_thresholds;" not in sql


@pytest.mark.parametrize("direction", ["upgrade", "downgrade"])
def test_offline_environment_never_creates_engine(monkeypatch, direction):
    from app.core.config import get_settings
    def forbidden(*args, **kwargs):
        pytest.fail("Offline migration must not open an engine")
    monkeypatch.setattr(sa, "create_engine", forbidden)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/offline_only")
    get_settings.cache_clear()
    out = StringIO()
    try:
        config = Config(str(BACKEND / "alembic.ini"), output_buffer=out)
        if direction == "upgrade":
            command.upgrade(config, "head", sql=True)
        else:
            command.downgrade(config, f"{REVISION}:{PARENT}", sql=True)
    finally:
        get_settings.cache_clear()
    sql = out.getvalue()
    assert "COMMIT;" in sql and REVISION in sql and PARENT in sql
    if direction == "upgrade":
        assert len(Base.metadata.tables) == 19
        assert sql.count("CREATE TABLE ") == 20
        for name in Base.metadata.tables:
            assert f"CREATE TABLE {name} (" in sql
    else:
        assert sql.count("DROP TABLE ") == 2
        assert "DROP TABLE inventory_thresholds;" not in sql
