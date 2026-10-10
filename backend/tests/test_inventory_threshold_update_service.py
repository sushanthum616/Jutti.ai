"""Database-free boundary, replay, evidence, and atomic-branch checks."""
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

import app.services.inventory_threshold_configuration as initial
import app.services.inventory_threshold_update as svc
import app.repositories.inventory_threshold_update as repo
from app.schemas.inventory_threshold_update import InventoryThresholdUpdateRequest as Request

KEY = UUID("00000000-0000-4000-8000-000000000001")
NOW = datetime(2026, 10, 9, tzinfo=timezone.utc)


def request(**changes):
    return Request(**(dict(ingredient_id=3, idempotency_key=KEY,
                           expected_threshold_id=8, expected_revision=1,
                           threshold_quantity=Decimal("3"), unit="kg") | changes))


def command(req=None, **changes):
    req = req or request()
    return dict(id=7, restaurant_id=1, recorded_by_user_id=2,
                requested_ingredient_id=req.ingredient_id, idempotency_key=req.idempotency_key,
                kind="threshold_update", version=1,
                expected_threshold_id=req.expected_threshold_id,
                expected_revision=req.expected_revision,
                threshold_quantity=req.threshold_quantity, unit=req.unit, registered_at=NOW,
                request_fingerprint=initial.threshold_update_request_fingerprint(1, 2, req)) | changes


def event(**changes):
    return dict(id=9, restaurant_id=1, command_id=7, recorded_by_user_id=2,
                ingredient_id=3, threshold_id=8, previous_quantity=Decimal(2),
                previous_unit="kg", new_quantity=Decimal(3), new_unit="kg",
                previous_revision=1, new_revision=2, evidence_version=2,
                outcome="updated", configured_at=NOW) | changes


def policy(**changes):
    return dict(id=8, restaurant_id=1, ingredient_id=3, revision=1,
                threshold_quantity=Decimal(2), unit="kg") | changes


@pytest.fixture
def harness(monkeypatch):
    session = MagicMock()
    session.in_transaction.return_value = False
    session.new = session.dirty = session.deleted = ()
    bind = MagicMock(spec=Engine)
    bind.dialect = MagicMock(name="dialect")
    bind.dialect.name = "postgresql"
    session.get_bind.return_value = bind
    connection = session.connection.return_value
    connection.connection.driver_connection.autocommit = False
    connection.get_isolation_level.return_value = "READ COMMITTED"
    actor = MagicMock(return_value=dict(restaurant_id=1, is_active=True, role="owner"))
    monkeypatch.setattr(initial, "lock_configuration_actor", actor)
    seams = {"actor": actor}
    for name in ("lock_command_key", "get_registered_command", "insert_registered_command",
                 "get_configuration_event", "lock_configuration_ingredient",
                 "lock_ingredient_thresholds", "update_threshold", "insert_configuration_event",
                 "get_threshold_review"):
        seams[name] = MagicMock()
        monkeypatch.setattr(svc, name, seams[name])
    seams["get_registered_command"].return_value = command()
    seams["get_configuration_event"].return_value = event()
    seams["lock_configuration_ingredient"].return_value = dict(restaurant_id=1, is_active=True, unit="kg")
    seams["lock_ingredient_thresholds"].return_value = [policy()]
    seams["update_threshold"].return_value = [policy(revision=2, threshold_quantity=Decimal(3))]
    seams["insert_configuration_event"].return_value = event()
    return session, seams


def invoke(harness, req=None):
    return svc.update_inventory_threshold(harness[0], 1, 2, req or request())


def test_replay_before_current_domain_and_two_actor_checks(harness):
    session, seams = harness
    result = invoke(harness)
    assert result.new_revision == 2 and result.configured_at == NOW
    assert session.commit.call_count == 2 and seams["actor"].call_count == 2
    seams["lock_configuration_ingredient"].assert_not_called()
    seams["update_threshold"].assert_not_called()
    seams["insert_configuration_event"].assert_not_called()


def test_register_then_atomic_change(harness):
    session, seams = harness
    seams["get_registered_command"].side_effect = [None, command()]
    seams["insert_registered_command"].return_value = command()
    seams["get_configuration_event"].return_value = None
    result = invoke(harness)
    assert result.previous_quantity == Decimal(2) and result.outcome == "updated"
    assert session.commit.call_count == 2
    seams["update_threshold"].assert_called_once_with(session, 1, 3, 8, 1, Decimal(3))
    assert seams["insert_registered_command"].call_args.kwargs["expected_revision"] == 1


def test_noop_audits_without_policy_update(harness):
    session, seams = harness
    req = request(threshold_quantity=Decimal(2))
    seams["get_registered_command"].return_value = command(req)
    seams["get_configuration_event"].return_value = None
    seams["insert_configuration_event"].return_value = event(
        new_quantity=Decimal(2), new_revision=1, outcome="unchanged")
    assert invoke(harness, req).outcome == "unchanged"
    seams["update_threshold"].assert_not_called()
    assert seams["insert_configuration_event"].call_args.kwargs["previous_revision"] == 1


@pytest.mark.parametrize("changes", [
    {"threshold_quantity": Decimal(4)}, {"expected_revision": 2},
    {"expected_threshold_id": 9}, {"ingredient_id": 4}, {"unit": "g"},
])
def test_changed_input_key_conflict(harness, changes):
    with pytest.raises(svc.InventoryThresholdUpdateError, match="idempotency_conflict"):
        invoke(harness, request(**changes))
    assert harness[0].commit.call_count == 0


def test_recognized_initial_kind_conflict(harness):
    req = initial.InventoryThresholdConfigurationRequest(
        ingredient_id=3, idempotency_key=KEY, threshold_quantity=Decimal(3), unit="kg")
    row = command(kind="initial_configuration", expected_revision=None, expected_threshold_id=None,
                  request_fingerprint=initial.threshold_configuration_request_fingerprint(1, 2, req))
    harness[1]["get_registered_command"].return_value = row
    with pytest.raises(svc.InventoryThresholdUpdateError, match="idempotency_conflict"):
        invoke(harness)


@pytest.mark.parametrize("changes", [
    {"version": True}, {"kind": "invalid"}, {"request_fingerprint": "f" * 64},
    {"expected_revision": None}, {"threshold_quantity": "3.0000"},
    {"registered_at": NOW.replace(tzinfo=None)}, {"id": True}, {"extra": 1},
])
def test_corrupt_command_precedes_input_conflict(harness, changes):
    harness[1]["get_registered_command"].return_value = command(**changes)
    with pytest.raises(svc.InventoryThresholdUpdateError, match="threshold_command_inconsistent"):
        invoke(harness, request(unit="g"))


@pytest.mark.parametrize("changes", [
    {"restaurant_id": 2}, {"command_id": 8}, {"recorded_by_user_id": 4},
    {"ingredient_id": 4}, {"threshold_id": 9}, {"previous_quantity": None},
    {"previous_unit": "g"}, {"new_quantity": Decimal(4)}, {"new_unit": "g"},
    {"previous_revision": 2}, {"new_revision": 3}, {"evidence_version": 1},
    {"outcome": "created"}, {"configured_at": NOW.replace(tzinfo=None)},
    {"previous_quantity": "2.0000"}, {"extra": 1},
])
def test_corrupt_replay_event_fails_without_domain_lookup(harness, changes):
    harness[1]["get_configuration_event"].return_value = event(**changes)
    with pytest.raises(svc.InventoryThresholdUpdateError, match="threshold_command_inconsistent"):
        invoke(harness)
    harness[1]["lock_configuration_ingredient"].assert_not_called()
    assert harness[0].commit.call_count == 1


@pytest.mark.parametrize("changes,error", [
    ({"id": 9}, "threshold_review_changed"), ({"revision": 2}, "threshold_review_changed"),
    ({"revision": True}, "threshold_state_inconsistent"),
    ({"restaurant_id": 2}, "threshold_state_inconsistent"),
    ({"ingredient_id": 4}, "threshold_state_inconsistent"),
    ({"unit": "g"}, "threshold_state_inconsistent"),
    ({"threshold_quantity": "2.0000"}, "threshold_state_inconsistent"),
    ({"threshold_quantity": Decimal("NaN")}, "threshold_state_inconsistent"),
])
def test_locked_policy_validation_and_stale_review(harness, changes, error):
    harness[1]["get_configuration_event"].return_value = None
    harness[1]["lock_ingredient_thresholds"].return_value = [policy(**changes)]
    with pytest.raises(svc.InventoryThresholdUpdateError, match=error):
        invoke(harness)
    assert harness[0].commit.call_count == 1
    harness[1]["insert_configuration_event"].assert_not_called()


@pytest.mark.parametrize("policies,error", [
    ([], "threshold_not_found"), ([policy(), policy(id=9)], "threshold_state_inconsistent"),
])
def test_missing_or_duplicate_policy(harness, policies, error):
    harness[1]["get_configuration_event"].return_value = None
    harness[1]["lock_ingredient_thresholds"].return_value = policies
    with pytest.raises(svc.InventoryThresholdUpdateError, match=error):
        invoke(harness)


@pytest.mark.parametrize("ingredient,error", [
    (None, "ingredient_not_found"),
    (dict(restaurant_id=2, is_active=True, unit="kg"), "ingredient_not_found"),
    (dict(restaurant_id=1, is_active=False, unit="kg"), "ingredient_inactive"),
    (dict(restaurant_id=1, is_active=True, unit="g"), "unit_mismatch"),
    (dict(restaurant_id=1, is_active=True, unit=" "), "threshold_state_inconsistent"),
])
def test_ingredient_eligibility(harness, ingredient, error):
    harness[1]["get_configuration_event"].return_value = None
    harness[1]["lock_configuration_ingredient"].return_value = ingredient
    with pytest.raises(svc.InventoryThresholdUpdateError, match=error):
        invoke(harness)
    harness[1]["lock_ingredient_thresholds"].assert_not_called()


@pytest.mark.parametrize("rows", [[], [policy(), policy()], [policy(revision=1)],
    [policy(revision=2, threshold_quantity=Decimal(4))], [policy(id=9, revision=2)],
])
def test_cas_return_must_prove_exact_mutation(harness, rows):
    harness[1]["get_configuration_event"].return_value = None
    harness[1]["update_threshold"].return_value = rows
    with pytest.raises(svc.InventoryThresholdUpdateError, match="threshold_state_inconsistent"):
        invoke(harness)
    harness[1]["insert_configuration_event"].assert_not_called()
    harness[0].rollback.assert_called_once()


def test_fresh_event_must_match_locked_previous_quantity(harness):
    harness[1]["get_configuration_event"].return_value = None
    harness[1]["insert_configuration_event"].return_value = event(previous_quantity=Decimal(1))
    with pytest.raises(svc.InventoryThresholdUpdateError, match="threshold_command_inconsistent"):
        invoke(harness)
    assert harness[0].commit.call_count == 1
    harness[0].rollback.assert_called_once()


def test_changed_overflow_rejected_but_noop_allowed(harness):
    session, seams = harness
    req = request(expected_revision=2147483647)
    seams["get_registered_command"].return_value = command(req)
    seams["get_configuration_event"].return_value = None
    seams["lock_ingredient_thresholds"].return_value = [policy(revision=2147483647)]
    with pytest.raises(svc.InventoryThresholdUpdateError, match="threshold_revision_exhausted"):
        invoke(harness, req)
    seams["update_threshold"].assert_not_called()
    req = request(expected_revision=2147483647, threshold_quantity=Decimal(2))
    seams["get_registered_command"].return_value = command(req)
    seams["insert_configuration_event"].return_value = event(
        new_quantity=Decimal(2), previous_revision=2147483647,
        new_revision=2147483647, outcome="unchanged")
    assert invoke(harness, req).new_revision == 2147483647


@pytest.mark.parametrize("actor", [
    None, dict(restaurant_id=2, is_active=True, role="owner"),
    dict(restaurant_id=1, is_active=False, role="owner"),
    dict(restaurant_id=1, is_active=True, role="staff"),
])
def test_ineligible_current_actor_blocks_even_replay(harness, actor):
    harness[1]["actor"].return_value = actor
    with pytest.raises(svc.InventoryThresholdUpdateError, match="actor_not_eligible"):
        invoke(harness)
    harness[1]["get_registered_command"].assert_not_called()


def test_actor_revocation_between_phases(harness):
    harness[1]["actor"].side_effect = [
        dict(restaurant_id=1, is_active=True, role="owner"),
        dict(restaurant_id=1, is_active=False, role="owner")]
    with pytest.raises(svc.InventoryThresholdUpdateError, match="actor_not_eligible"):
        invoke(harness)
    assert harness[0].commit.call_count == 1


@pytest.mark.parametrize("phase", ["registration", "execution"])
def test_uncertain_commit_keeps_phase_and_no_secrets(harness, phase):
    harness[0].commit.side_effect = [RuntimeError("secret")] if phase == "registration" else [None, RuntimeError("secret")]
    with pytest.raises(svc.InventoryThresholdUpdateError) as failure:
        invoke(harness)
    assert failure.value.code == "commit_outcome_unknown" and failure.value.phase == phase
    assert "secret" not in str(failure.value)


@pytest.mark.parametrize("sqlstate,error", [
    ("40001", "transaction_retry_required"), ("40P01", "transaction_retry_required"),
    ("55P03", "transaction_retry_required"), ("XX000", "database_error"),
])
def test_sanitized_database_errors(harness, sqlstate, error):
    original = Exception("secret")
    original.sqlstate = sqlstate
    harness[1]["get_registered_command"].side_effect = OperationalError("private SQL", {}, original)
    with pytest.raises(svc.InventoryThresholdUpdateError, match=error) as failure:
        invoke(harness)
    assert failure.value.phase == "registration" and "secret" not in str(failure.value)


@pytest.mark.parametrize("changes", [{"extra": 1}, {"expected_revision": True},
    {"threshold_quantity": 3.1}])
def test_validation_bypass_rejected_before_session(harness, changes):
    with pytest.raises((ValidationError, ValueError)):
        invoke(harness, request().model_copy(update=changes))
    assert not harness[0].mock_calls


@pytest.mark.parametrize("attr", ["new", "dirty", "deleted", "in_transaction"])
def test_pending_session_rejected(harness, attr):
    if attr == "in_transaction":
        harness[0].in_transaction.return_value = True
    else:
        setattr(harness[0], attr, [object()])
    with pytest.raises(svc.InventoryThresholdUpdateError, match="fresh_session_required"):
        invoke(harness)
    harness[1]["actor"].assert_not_called()


@pytest.mark.parametrize("bind,error", [(None, "engine_bound_session_required"), ("sqlite", "postgresql_required")])
def test_engine_and_postgres_boundary(harness, bind, error):
    if bind is None:
        harness[0].get_bind.return_value = None
    else:
        harness[0].get_bind.return_value.dialect.name = bind
    with pytest.raises(svc.InventoryThresholdUpdateError, match=error):
        invoke(harness)


@pytest.mark.parametrize("isolation,autocommit", [("SERIALIZABLE", False), ("READ COMMITTED", True)])
def test_transaction_boundaries(harness, isolation, autocommit):
    connection = harness[0].connection.return_value
    connection.get_isolation_level.return_value = isolation
    connection.connection.driver_connection.autocommit = autocommit
    with pytest.raises(svc.InventoryThresholdUpdateError, match="read_committed_transaction_required"):
        invoke(harness)
    harness[1]["actor"].assert_not_called()


def test_review_one_snapshot_authorized_and_committed(harness):
    session, seams = harness
    seams["get_threshold_review"].return_value = dict(
        restaurant_id=1, ingredient_id=3, is_active=True, ingredient_unit="kg",
        threshold_id=8, policy_restaurant_id=1, policy_ingredient_id=3,
        threshold_quantity=Decimal(2), unit="kg", revision=1)
    result = svc.review_inventory_threshold(session, 1, 2, 3)
    assert result.threshold_id == 8 and result.revision == 1
    assert result.model_dump(mode="json")["threshold_quantity"] == "2.0000"
    assert session.commit.call_count == 1
    seams["lock_command_key"].assert_not_called()
    seams["update_threshold"].assert_not_called()


@pytest.mark.parametrize("changes,error", [
    ({"threshold_id": None}, "threshold_not_found"),
    ({"is_active": False}, "ingredient_inactive"),
    ({"unit": "g"}, "threshold_state_inconsistent"),
    ({"policy_restaurant_id": 2}, "threshold_state_inconsistent"),
    ({"revision": True}, "threshold_state_inconsistent"),
])
def test_review_rejects_invalid_snapshot(harness, changes, error):
    harness[1]["get_threshold_review"].return_value = dict(
        restaurant_id=1, ingredient_id=3, is_active=True, ingredient_unit="kg",
        threshold_id=8, policy_restaurant_id=1, policy_ingredient_id=3,
        threshold_quantity=Decimal(2), unit="kg", revision=1) | changes
    with pytest.raises(svc.InventoryThresholdUpdateError, match=error):
        svc.review_inventory_threshold(harness[0], 1, 2, 3)


def test_review_missing_ingredient(harness):
    harness[1]["get_threshold_review"].return_value = None
    with pytest.raises(svc.InventoryThresholdUpdateError, match="ingredient_not_found"):
        svc.review_inventory_threshold(harness[0], 1, 2, 3)


def test_repository_sql_guards_and_coherent_join():
    session = MagicMock()
    repo.update_threshold(session, 1, 3, 8, 4, Decimal(9))
    statement = session.execute.call_args.args[0]
    sql = str(statement)
    for predicate in ("restaurant_id =", "ingredient_id =", "id =", "revision ="):
        assert predicate in sql
    assert "RETURNING" in sql
    repo.get_threshold_review(session, 1, 3)
    sql = str(session.execute.call_args.args[0])
    assert "LEFT OUTER JOIN inventory_thresholds" in sql
    assert "ingredients.restaurant_id =" in sql
    assert "FOR UPDATE" not in sql
    repo.lock_ingredient_thresholds(session, 3)
    assert "FOR UPDATE" in str(session.execute.call_args.args[0])
