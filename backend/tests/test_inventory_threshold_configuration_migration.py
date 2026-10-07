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


def test_revision_is_only_linear_head():
    script = scripts()
    assert script.get_heads() == [REVISION]
    rev = script.get_revision(REVISION)
    assert rev.down_revision == PARENT and rev.dependencies is None and rev.branch_labels == set()


def test_additive_tables_exactly_match_models_and_support_policy_key(monkeypatch):
    operations, sql = capture("upgrade", monkeypatch)
    assert [type(o) for o in operations] == [ops.CreateUniqueConstraintOp, ops.CreateTableOp, ops.CreateTableOp, ops.ExecuteSQLOp, ops.ExecuteSQLOp, ops.ExecuteSQLOp]
    key = operations[0]
    assert key.table_name == "inventory_thresholds"
    assert key.constraint_name == "uq_inventory_thresholds_scope_id"
    assert key.columns == ["restaurant_id", "ingredient_id", "id"]
    for op, model in zip(operations[1:3], [InventoryThresholdCommand, InventoryThresholdConfigurationEvent]):
        assert signature(op.to_table()) == signature(model.__table__)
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
        assert len(Base.metadata.tables) == 17
        assert sql.count("CREATE TABLE ") == 18
        for name in Base.metadata.tables:
            assert f"CREATE TABLE {name} (" in sql
    else:
        assert sql.count("DROP TABLE ") == 2
        assert "DROP TABLE inventory_thresholds;" not in sql
