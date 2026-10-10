"""Existing initial service compatibility with revisioned persistence only."""
from decimal import Decimal

import pytest

import app.services.inventory_threshold_configuration as svc
from app.schemas.inventory_threshold_update import InventoryThresholdUpdateRequest
from test_inventory_threshold_configuration_service import harness, command, event, request


def update_command(**changes):
    value = InventoryThresholdUpdateRequest(**request().model_dump(),
        expected_threshold_id=8, expected_revision=1)
    return command(kind="threshold_update", expected_threshold_id=8, expected_revision=1,
        request_fingerprint=svc.threshold_update_request_fingerprint(1, 2, value)) | changes


def test_valid_update_kind_in_shared_namespace_is_conflict_not_corruption(harness):
    session, seams = harness
    seams["get_registered_command"].return_value = update_command()
    with pytest.raises(svc.InventoryThresholdConfigurationError) as failure:
        svc.configure_inventory_threshold(session, 1, 2, request())
    assert failure.value.code == "idempotency_conflict"
    assert session.commit.call_count == 0
    seams["get_configuration_event"].assert_not_called()
    seams["lock_configuration_ingredient"].assert_not_called()


@pytest.mark.parametrize("change", [
    {"expected_threshold_id": None}, {"expected_revision": None},
    {"expected_revision": True}, {"version": 2}, {"request_fingerprint": "f" * 64},
])
def test_malformed_update_evidence_remains_integrity_error(harness, change):
    session, seams = harness
    seams["get_registered_command"].return_value = update_command(**change)
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="threshold_command_inconsistent"):
        svc.configure_inventory_threshold(session, 1, 2, request())
    assert session.commit.call_count == 0


@pytest.mark.parametrize("change", [{"expected_threshold_id": 8}, {"expected_revision": 1}])
def test_initial_command_cannot_hide_update_expectations(harness, change):
    session, seams = harness
    seams["get_registered_command"].return_value = command(**change)
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="threshold_command_inconsistent"):
        svc.configure_inventory_threshold(session, 1, 2, request())


@pytest.mark.parametrize("saved", [
    event(evidence_version=1, previous_revision=None, new_revision=None),
    event(evidence_version=2, previous_revision=None, new_revision=1),
    event(outcome="unchanged", previous_quantity=Decimal(2), previous_unit="kg",
        evidence_version=2, previous_revision=6, new_revision=6),
])
def test_legacy_and_versioned_initial_replay_do_not_touch_current_policy(harness, saved):
    session, seams = harness
    seams["get_configuration_event"].return_value = saved
    result = svc.configure_inventory_threshold(session, 1, 2, request())
    assert result.event_id == saved["id"]
    assert set(result.model_dump()) == {
        "ingredient_id", "idempotency_key", "threshold_quantity", "unit",
        "command_id", "event_id", "threshold_id", "restaurant_id",
        "recorded_by_user_id", "outcome", "registered_at", "configured_at",
    }
    seams["lock_configuration_ingredient"].assert_not_called()
    seams["insert_configuration_event"].assert_not_called()
    assert session.commit.call_count == 2


@pytest.mark.parametrize("change", [
    {"evidence_version": 1, "new_revision": 1},
    {"evidence_version": True}, {"evidence_version": 3},
    {"evidence_version": 2, "new_revision": None},
    {"evidence_version": 2, "previous_revision": 1, "new_revision": 2},
    {"evidence_version": 2, "new_revision": True},
])
def test_revision_evidence_inconsistency_fails_without_domain_access(harness, change):
    session, seams = harness
    seams["get_configuration_event"].return_value = event(**change)
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="threshold_command_inconsistent"):
        svc.configure_inventory_threshold(session, 1, 2, request())
    seams["lock_configuration_ingredient"].assert_not_called()


def test_new_same_value_initial_command_records_current_revision_without_increment(harness):
    session, seams = harness
    seams["get_configuration_event"].return_value = None
    seams["lock_configuration_ingredient"].return_value = dict(restaurant_id=1, is_active=True, unit="kg")
    seams["get_ingredient_thresholds"].return_value = [
        dict(id=8, restaurant_id=1, ingredient_id=3, threshold_quantity=Decimal(2),
             unit="kg", revision=6)]
    seams["insert_configuration_event"].return_value = event(
        outcome="unchanged", previous_quantity=Decimal(2), previous_unit="kg",
        evidence_version=2, previous_revision=6, new_revision=6)
    assert svc.configure_inventory_threshold(session, 1, 2, request()).outcome == "unchanged"
    recorded = seams["insert_configuration_event"].call_args.kwargs
    assert recorded["evidence_version"] == 2
    assert recorded["previous_revision"] == recorded["new_revision"] == 6
    seams["insert_threshold"].assert_not_called()


@pytest.mark.parametrize("revision", [None, 0, -1, True, "1", 1.0, 2147483648])
def test_current_policy_revision_is_validated_before_new_success(harness, revision):
    session, seams = harness
    seams["get_configuration_event"].return_value = None
    seams["lock_configuration_ingredient"].return_value = dict(restaurant_id=1, is_active=True, unit="kg")
    seams["get_ingredient_thresholds"].return_value = [
        dict(id=8, restaurant_id=1, ingredient_id=3, threshold_quantity=Decimal(2),
             unit="kg", revision=revision)]
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="threshold_state_inconsistent"):
        svc.configure_inventory_threshold(session, 1, 2, request())
    seams["insert_configuration_event"].assert_not_called()
