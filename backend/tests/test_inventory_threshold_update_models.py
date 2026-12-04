"""Revisioned threshold persistence contracts, compiled without a database."""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.models import Base, InventoryThreshold, InventoryThresholdCommand, InventoryThresholdConfigurationEvent

EXPECTED_POLICY = "(kind = 'initial_configuration' AND expected_threshold_id IS NULL AND expected_revision IS NULL) OR (kind = 'threshold_update' AND expected_threshold_id IS NOT NULL AND expected_revision IS NOT NULL AND expected_threshold_id > 0 AND expected_revision > 0)"
SNAPSHOT_OUTCOME = "(evidence_version = 1 AND previous_revision IS NULL AND new_revision IS NULL AND ((outcome = 'created' AND previous_quantity IS NULL AND previous_unit IS NULL) OR (outcome = 'unchanged' AND previous_quantity IS NOT NULL AND previous_unit IS NOT NULL AND previous_quantity = new_quantity AND previous_unit = new_unit))) OR (evidence_version = 2 AND ((outcome = 'created' AND previous_quantity IS NULL AND previous_unit IS NULL AND previous_revision IS NULL AND new_revision IS NOT NULL AND new_revision = 1) OR (outcome = 'unchanged' AND previous_quantity IS NOT NULL AND previous_unit IS NOT NULL AND previous_revision IS NOT NULL AND new_revision IS NOT NULL AND previous_revision > 0 AND new_revision = previous_revision AND previous_quantity = new_quantity AND previous_unit = new_unit) OR (outcome = 'updated' AND previous_quantity IS NOT NULL AND previous_unit IS NOT NULL AND previous_revision IS NOT NULL AND new_revision IS NOT NULL AND previous_revision > 0 AND new_revision::bigint = previous_revision::bigint + 1 AND previous_quantity <> new_quantity AND previous_unit = new_unit)))"


def checks(model):
    return {constraint.name: str(constraint.sqltext) for constraint in model.__table__.constraints
            if isinstance(constraint, sa.CheckConstraint)}


def test_policy_revision_is_positive_required_and_only_insert_default():
    column = InventoryThreshold.__table__.c.revision
    assert isinstance(column.type, sa.Integer) and not column.nullable
    assert str(column.server_default.arg) == "1"
    assert column.default is column.onupdate is column.server_onupdate is None
    assert checks(InventoryThreshold)["ck_inventory_thresholds_revision_positive"] == "revision > 0"


def test_update_intent_can_bind_missing_policy_without_a_foreign_key():
    table = InventoryThresholdCommand.__table__
    for name in ("expected_threshold_id", "expected_revision"):
        column = table.c[name]
        assert isinstance(column.type, sa.Integer) and column.nullable
        assert not column.foreign_keys
        assert column.default is column.server_default is None
    assert checks(InventoryThresholdCommand)["ck_threshold_commands_version"] == "version = 1"
    assert checks(InventoryThresholdCommand)["ck_threshold_commands_expected_policy"] == EXPECTED_POLICY
    assert checks(InventoryThresholdCommand)["ck_threshold_commands_kind"] == "kind IN ('initial_configuration', 'threshold_update')"


def test_event_version_distinguishes_legacy_and_new_revision_evidence():
    table = InventoryThresholdConfigurationEvent.__table__
    assert isinstance(table.c.evidence_version.type, sa.Integer)
    assert not table.c.evidence_version.nullable and str(table.c.evidence_version.server_default.arg) == "2"
    for name in ("previous_revision", "new_revision"):
        column = table.c[name]
        assert isinstance(column.type, sa.Integer) and column.nullable
        assert column.default is column.server_default is None
    assert checks(InventoryThresholdConfigurationEvent)["ck_threshold_events_snapshot_outcome"] == SNAPSHOT_OUTCOME
    # Explicit non-null guards prevent SQL UNKNOWN from accepting invalid evidence.
    assert "previous_revision IS NOT NULL AND new_revision IS NOT NULL" in SNAPSHOT_OUTCOME
    assert "new_revision::bigint = previous_revision::bigint + 1" in SNAPSHOT_OUTCOME
    assert "previous_quantity <> new_quantity AND previous_unit = new_unit" in SNAPSHOT_OUTCOME


def test_extension_preserves_table_count_namespace_and_one_event_per_command():
    assert len(Base.metadata.tables) == 19
    command = InventoryThresholdCommand.__table__
    event = InventoryThresholdConfigurationEvent.__table__
    assert ("restaurant_id", "idempotency_key") in {
        tuple(c.columns.keys()) for c in command.constraints if isinstance(c, sa.UniqueConstraint)
    }
    assert ("command_id",) in {
        tuple(c.columns.keys()) for c in event.constraints if isinstance(c, sa.UniqueConstraint)
    }
    for model in (InventoryThreshold, InventoryThresholdCommand, InventoryThresholdConfigurationEvent):
        ddl = str(CreateTable(model.__table__).compile(dialect=postgresql.dialect()))
        assert "ON DELETE CASCADE" not in ddl
        assert not sa.inspect(model).relationships
        assert all(len(c.name.encode()) <= 63 for c in model.__table__.constraints if c.name)
