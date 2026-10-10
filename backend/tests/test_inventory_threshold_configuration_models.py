"""Threshold evidence metadata checks without database execution."""
from decimal import Decimal
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.models import Base, InventoryThresholdCommand, InventoryThresholdConfigurationEvent
from test_inventory_threshold_update_models import EXPECTED_POLICY, SNAPSHOT_OUTCOME


@pytest.mark.parametrize("model,timestamp,nullable", [
    (InventoryThresholdCommand, "registered_at", {"expected_threshold_id", "expected_revision"}),
    (InventoryThresholdConfigurationEvent, "configured_at", {"previous_quantity", "previous_unit", "previous_revision", "new_revision"}),
])
def test_required_exact_types_and_only_database_timestamp_default(model, timestamp, nullable):
    table = model.__table__
    assert {c.name for c in table.c if c.nullable} == nullable
    assert tuple(table.primary_key.columns.keys()) == ("id",)
    assert not table.indexes and not sa.inspect(model).relationships
    for c in table.c:
        assert c.default is c.onupdate is c.server_onupdate is None
        if c.name == timestamp:
            assert c.type.timezone and str(c.server_default.arg) == "now()"
        elif c.name == "evidence_version":
            assert str(c.server_default.arg) == "2"
        else:
            assert c.server_default is None
        if "quantity" in c.name:
            assert c.type.python_type is Decimal
            assert (c.type.precision, c.type.scale) == (12, 4)
        elif c.name.endswith("unit"):
            assert c.type.length == 50
        elif c.name.endswith("_id") or c.name in {"id", "version", "evidence_version", "expected_revision", "previous_revision", "new_revision"}:
            assert isinstance(c.type, sa.Integer)
    ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))
    assert "ON DELETE CASCADE" not in ddl
    assert ddl.count("DEFAULT") == (2 if model is InventoryThresholdConfigurationEvent else 1)


def test_registry_snapshot_can_bind_missing_target_but_actor_is_scoped():
    t = InventoryThresholdCommand.__table__
    assert not t.c.requested_ingredient_id.foreign_keys
    assert t.c.idempotency_key.type.as_uuid and t.c.idempotency_key.type.python_type is UUID
    assert t.c.request_fingerprint.type.length == 64
    assert t.c.kind.type.length == 32
    assert {(c.name, tuple(c.columns.keys())) for c in t.constraints if isinstance(c, sa.UniqueConstraint)} == {
        ("uq_threshold_commands_scope_key", ("restaurant_id", "idempotency_key")),
        ("uq_threshold_commands_scope_snapshot", ("restaurant_id", "id", "recorded_by_user_id", "requested_ingredient_id")),
    }
    checks = {c.name: str(c.sqltext) for c in t.constraints if isinstance(c, sa.CheckConstraint)}
    assert checks == {
        "ck_threshold_commands_ingredient_positive": "requested_ingredient_id > 0",
        "ck_threshold_commands_version": "version = 1",
        "ck_threshold_commands_kind": "kind IN ('initial_configuration', 'threshold_update')",
        "ck_threshold_commands_expected_policy": EXPECTED_POLICY,
        "ck_threshold_commands_fingerprint": "request_fingerprint ~ '^[0-9a-f]{64}$'",
        "ck_threshold_commands_quantity_range": "threshold_quantity >= 0 AND threshold_quantity < 100000000",
        "ck_threshold_commands_unit": "unit ~ '[^[:space:]]'",
    }


def test_event_snapshots_have_explicit_null_guards_and_exact_equality():
    t = InventoryThresholdConfigurationEvent.__table__
    assert t.c.outcome.type.length == 16
    assert {(c.name, tuple(c.columns.keys())) for c in t.constraints if isinstance(c, sa.UniqueConstraint)} == {
        ("uq_threshold_events_command", ("command_id",)),
    }
    checks = {c.name: str(c.sqltext) for c in t.constraints if isinstance(c, sa.CheckConstraint)}
    assert checks == {
        "ck_threshold_events_outcome": "outcome IN ('created', 'unchanged', 'updated')",
        "ck_threshold_events_new_quantity_range": "new_quantity >= 0 AND new_quantity < 100000000",
        "ck_threshold_events_previous_quantity_range": "previous_quantity IS NULL OR (previous_quantity >= 0 AND previous_quantity < 100000000)",
        "ck_threshold_events_new_unit": "new_unit ~ '[^[:space:]]'",
        "ck_threshold_events_previous_unit": "previous_unit IS NULL OR previous_unit ~ '[^[:space:]]'",
        "ck_threshold_events_snapshot_outcome": SNAPSHOT_OUTCOME,
    }


def test_scoped_evidence_foreign_keys_match_unique_parent_keys():
    expected = {
        "inventory_threshold_commands": {
            (("restaurant_id",), ("restaurants.id",)),
            (("restaurant_id", "recorded_by_user_id"), ("users.restaurant_id", "users.id")),
        },
        "inventory_threshold_configuration_events": {
            (("restaurant_id",), ("restaurants.id",)),
            (("restaurant_id", "recorded_by_user_id"), ("users.restaurant_id", "users.id")),
            (("restaurant_id", "ingredient_id"), ("ingredients.restaurant_id", "ingredients.id")),
            (("restaurant_id", "ingredient_id", "threshold_id"), ("inventory_thresholds.restaurant_id", "inventory_thresholds.ingredient_id", "inventory_thresholds.id")),
            (("restaurant_id", "command_id", "recorded_by_user_id", "ingredient_id"), ("inventory_threshold_commands.restaurant_id", "inventory_threshold_commands.id", "inventory_threshold_commands.recorded_by_user_id", "inventory_threshold_commands.requested_ingredient_id")),
        },
    }
    positions = {t.name: i for i, t in enumerate(Base.metadata.sorted_tables)}
    for model in (InventoryThresholdCommand, InventoryThresholdConfigurationEvent):
        t = model.__table__
        assert {(tuple(e.parent.name for e in fk.elements), tuple(e.target_fullname for e in fk.elements)) for fk in t.foreign_key_constraints} == expected[t.name]
        for fk in t.foreign_key_constraints:
            assert fk.ondelete == "RESTRICT"
            p = fk.referred_table
            keys = {tuple(p.primary_key.columns.keys())} | {tuple(c.columns.keys()) for c in p.constraints if isinstance(c, sa.UniqueConstraint)}
            assert tuple(e.column.name for e in fk.elements) in keys
            assert positions[p.name] < positions[t.name]
        for c in t.constraints:
            if c.name:
                assert len(c.name.encode()) <= 63
