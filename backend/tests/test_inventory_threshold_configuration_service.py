from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

import app.services.inventory_threshold_configuration as svc
import app.repositories.inventory_threshold_configuration as repo
from app.schemas.inventory_threshold_configuration import InventoryThresholdConfigurationRequest as Request

KEY = UUID("00000000-0000-4000-8000-000000000001")
NOW = datetime(2026, 10, 6, tzinfo=timezone.utc)


def request(**changes):
    return Request(**dict(ingredient_id=3, idempotency_key=KEY,
                          threshold_quantity=Decimal("2"), unit="kg") | changes)


def command(req=None, **changes):
    req = req or request()
    return dict(id=7, restaurant_id=1, recorded_by_user_id=2,
                requested_ingredient_id=req.ingredient_id, idempotency_key=req.idempotency_key,
                version=1, kind="initial_configuration",
                request_fingerprint=svc.threshold_configuration_request_fingerprint(1, 2, req),
                threshold_quantity=req.threshold_quantity, unit=req.unit, registered_at=NOW) | changes


def event(**changes):
    return dict(id=9, restaurant_id=1, command_id=7, recorded_by_user_id=2,
                ingredient_id=3, threshold_id=8, previous_quantity=None, previous_unit=None,
                new_quantity=Decimal("2"), new_unit="kg", outcome="created", configured_at=NOW) | changes


@pytest.fixture
def harness(monkeypatch):
    session = MagicMock()
    session.in_transaction.return_value = False
    session.new = session.dirty = session.deleted = ()
    bind = MagicMock(spec=Engine)
    bind.dialect = MagicMock()
    bind.dialect.name = "postgresql"
    session.get_bind.return_value = bind
    connection = session.connection.return_value
    connection.connection.driver_connection.autocommit = False
    connection.get_isolation_level.return_value = "READ COMMITTED"
    seams = {}
    for name in ("lock_configuration_actor", "lock_command_key", "get_registered_command",
                 "insert_registered_command", "get_configuration_event", "lock_configuration_ingredient",
                 "get_ingredient_thresholds", "insert_threshold", "insert_configuration_event"):
        seams[name] = MagicMock()
        monkeypatch.setattr(svc, name, seams[name])
    seams["lock_configuration_actor"].return_value = dict(restaurant_id=1, is_active=True, role="owner")
    seams["get_registered_command"].return_value = command()
    seams["get_configuration_event"].return_value = event()
    return session, seams


def test_numeric_equivalence_zero_and_key_exclusion():
    assert svc.threshold_configuration_request_fingerprint(1, 2, request()) == svc.threshold_configuration_request_fingerprint(
        1, 2, request(threshold_quantity=Decimal("2.0000"), idempotency_key=UUID(int=1)),
    )
    assert svc.threshold_configuration_request_fingerprint(1, 2, request(threshold_quantity=Decimal("-0"))) == svc.threshold_configuration_request_fingerprint(
        1, 2, request(threshold_quantity=Decimal("0")))


def test_fingerprint_binds_actor_ingredient_and_exact_unit():
    fingerprint = svc.threshold_configuration_request_fingerprint(1, 2, request())
    assert fingerprint != svc.threshold_configuration_request_fingerprint(1, 4, request())
    assert fingerprint != svc.threshold_configuration_request_fingerprint(1, 2, request(unit=" kg"))
    assert fingerprint != svc.threshold_configuration_request_fingerprint(1, 2, request(ingredient_id=4))


@pytest.mark.parametrize("bypassed", [
    Request.model_construct(ingredient_id=True, idempotency_key=KEY, threshold_quantity=Decimal(2), unit="kg"),
    request().model_copy(update={"extra": 1}),
    request().model_copy(update={"threshold_quantity": 2.5}),
])
def test_bypassed_request_rejected_before_session_access(bypassed):
    session = MagicMock()
    with pytest.raises((ValidationError, ValueError)):
        svc.configure_inventory_threshold(session, 1, 2, bypassed)
    assert not session.mock_calls


def test_replay_commits_both_phases_and_skips_domain(harness):
    session, seams = harness
    result = svc.configure_inventory_threshold(session, 1, 2, request())
    assert result.event_id == 9
    assert result.configured_at == NOW
    assert session.commit.call_count == 2
    assert seams["lock_configuration_actor"].call_count == 2
    assert seams["lock_command_key"].call_count == 2
    seams["lock_configuration_ingredient"].assert_not_called()
    seams["get_ingredient_thresholds"].assert_not_called()
    seams["insert_configuration_event"].assert_not_called()


@pytest.mark.parametrize("changes", [
    {"id": True}, {"version": True}, {"request_fingerprint": "f" * 64},
    {"registered_at": datetime(2026, 1, 1)}, {"registered_at": 123}, {"unit": " "},
    {"threshold_quantity": Decimal("0.00001")}, {"unrecognized": 1},
])
def test_corrupt_command_rejected_before_incoming_conflict(harness, changes):
    session, seams = harness
    seams["get_registered_command"].return_value = command(**changes)
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="threshold_command_inconsistent"):
        svc.configure_inventory_threshold(session, 1, 2, request(unit="g"))
    assert session.commit.call_count == 0
    seams["lock_configuration_ingredient"].assert_not_called()


@pytest.mark.parametrize("changes", [
    {"command_id": 6}, {"recorded_by_user_id": 4}, {"restaurant_id": 4},
    {"ingredient_id": 4}, {"threshold_id": True}, {"new_quantity": Decimal(3)},
    {"new_unit": "g"}, {"previous_quantity": Decimal(2)}, {"outcome": "invalid"},
    {"configured_at": datetime(2026, 1, 1)}, {"configured_at": 123}, {"unrecognized": 1},
])
def test_corrupt_event_rejected_without_current_state(harness, changes):
    session, seams = harness
    seams["get_configuration_event"].return_value = event(**changes)
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="threshold_command_inconsistent"):
        svc.configure_inventory_threshold(session, 1, 2, request())
    assert session.commit.call_count == 1
    seams["lock_configuration_ingredient"].assert_not_called()


def test_creation_atomic_after_binding(harness):
    session, seams = harness
    seams["get_registered_command"].side_effect = [None, command()]
    seams["insert_registered_command"].return_value = command()
    seams["get_configuration_event"].return_value = None
    seams["lock_configuration_ingredient"].return_value = dict(restaurant_id=1, is_active=True, unit="kg")
    seams["get_ingredient_thresholds"].return_value = []
    seams["insert_threshold"].return_value = dict(id=8, revision=1)
    seams["insert_configuration_event"].return_value = event(evidence_version=2, previous_revision=None, new_revision=1)
    assert svc.configure_inventory_threshold(session, 1, 2, request()).outcome == "created"
    assert session.commit.call_count == 2
    assert seams["insert_configuration_event"].call_args.kwargs["previous_quantity"] is None


def test_registration_retained_after_missing_ingredient(harness):
    session, seams = harness
    seams["get_configuration_event"].return_value = None
    seams["lock_configuration_ingredient"].return_value = None
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="ingredient_not_found"):
        svc.configure_inventory_threshold(session, 1, 2, request())
    assert session.commit.call_count == 1
    session.rollback.assert_called_once()
    seams["insert_configuration_event"].assert_not_called()


def test_actor_revocation_between_phases(harness):
    session, seams = harness
    seams["lock_configuration_actor"].side_effect = [
        dict(restaurant_id=1, is_active=True, role="manager"),
        dict(restaurant_id=1, is_active=False, role="manager"),
    ]
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="actor_not_eligible"):
        svc.configure_inventory_threshold(session, 1, 2, request())
    assert session.commit.call_count == 1
    seams["get_configuration_event"].assert_not_called()


@pytest.mark.parametrize("phase", ["registration", "execution"])
def test_commit_failure_is_uncertain_and_stops(harness, phase):
    session, seams = harness
    session.commit.side_effect = [RuntimeError("secret")] if phase == "registration" else [None, RuntimeError("secret")]
    with pytest.raises(svc.InventoryThresholdConfigurationError) as failure:
        svc.configure_inventory_threshold(session, 1, 2, request())
    assert failure.value.code == "commit_outcome_unknown"
    assert failure.value.phase == phase
    assert "secret" not in str(failure.value)
    assert seams["get_configuration_event"].call_count == (phase == "execution")


def test_each_phase_checks_connection_isolation(harness):
    session, seams = harness
    session.connection.return_value.get_isolation_level.side_effect = ["READ COMMITTED", "SERIALIZABLE"]
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="read_committed_transaction_required"):
        svc.configure_inventory_threshold(session, 1, 2, request())
    assert session.commit.call_count == 1


@pytest.mark.parametrize("sqlstate,expected", [("40001", "transaction_retry_required"), ("XX000", "database_error")])
def test_database_failure_is_sanitized(harness, sqlstate, expected):
    session, seams = harness
    orig = Exception("secret")
    orig.sqlstate = sqlstate
    seams["get_registered_command"].side_effect = OperationalError("secret sql", {}, orig)
    with pytest.raises(svc.InventoryThresholdConfigurationError) as failure:
        svc.configure_inventory_threshold(session, 1, 2, request())
    assert failure.value.code == expected
    assert "secret" not in str(failure.value)
    assert session.commit.call_count == 0


def test_lock_hash_signed_stable_and_sql_statement_separate():
    key = repo.configuration_advisory_lock_key(1, KEY)
    assert -(2**63) <= key < 2**63
    assert key == repo.configuration_advisory_lock_key(1, KEY)
    assert key != repo.configuration_advisory_lock_key(2, KEY)
    session = MagicMock()
    repo.lock_command_key(session, 1, KEY)
    statement, params = session.execute.call_args.args
    assert str(statement) == "SELECT pg_advisory_xact_lock(:lock_key)"
    assert params == {"lock_key": key}
    assert "inventory_threshold_commands" not in str(statement)


@pytest.mark.parametrize("attribute,value,error", [
    ("in_transaction", True, "fresh_session_required"),
    ("new", [object()], "fresh_session_required"),
    ("dirty", [object()], "fresh_session_required"),
    ("deleted", [object()], "fresh_session_required"),
])
def test_fresh_session_preconditions(harness, attribute, value, error):
    session, seams = harness
    if attribute == "in_transaction":
        session.in_transaction.return_value = value
    else:
        setattr(session, attribute, value)
    with pytest.raises(svc.InventoryThresholdConfigurationError, match=error):
        svc.configure_inventory_threshold(session, 1, 2, request())
    seams["lock_configuration_actor"].assert_not_called()


@pytest.mark.parametrize("unit", [None, "", " ", "x" * 51, 1])
def test_malformed_current_unit_rejects_even_without_policy(harness, unit):
    session, seams = harness
    seams["get_configuration_event"].return_value = None
    seams["lock_configuration_ingredient"].return_value = dict(restaurant_id=1, is_active=True, unit=unit)
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="threshold_state_inconsistent"):
        svc.configure_inventory_threshold(session, 1, 2, request())
    assert session.commit.call_count == 1
    seams["get_ingredient_thresholds"].assert_not_called()


@pytest.mark.parametrize("change", [
    {"restaurant_id": 4}, {"ingredient_id": 4}, {"id": True}, {"unit": "g"},
    {"threshold_quantity": Decimal("NaN")}, {"threshold_quantity": 2.0},
    {"threshold_quantity": "2.0000"},
])
def test_invalid_policy_rejected_before_conflict(harness, change):
    session, seams = harness
    seams["get_configuration_event"].return_value = None
    seams["lock_configuration_ingredient"].return_value = dict(restaurant_id=1, is_active=True, unit="kg")
    seams["get_ingredient_thresholds"].return_value = [
        dict(id=8, restaurant_id=1, ingredient_id=3, threshold_quantity=Decimal("2"), unit="kg", revision=1) | change,
    ]
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="threshold_state_inconsistent"):
        svc.configure_inventory_threshold(session, 1, 2, request())
    assert session.commit.call_count == 1
    seams["insert_configuration_event"].assert_not_called()


def test_new_key_same_policy_produces_unchanged_audit(harness):
    session, seams = harness
    seams["get_configuration_event"].return_value = None
    seams["lock_configuration_ingredient"].return_value = dict(restaurant_id=1, is_active=True, unit="kg")
    seams["get_ingredient_thresholds"].return_value = [
        dict(id=8, restaurant_id=1, ingredient_id=3, threshold_quantity=Decimal("2.0000"), unit="kg", revision=1),
    ]
    seams["insert_configuration_event"].return_value = event(
        outcome="unchanged", previous_quantity=Decimal(2), previous_unit="kg",
        evidence_version=2, previous_revision=1, new_revision=1,
    )
    assert svc.configure_inventory_threshold(session, 1, 2, request()).outcome == "unchanged"
    assert session.commit.call_count == 2
    seams["insert_threshold"].assert_not_called()
    assert seams["insert_configuration_event"].call_args.kwargs["previous_quantity"] == Decimal(2)


def test_changed_canonical_input_conflicts_before_domain(harness):
    session, seams = harness
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="idempotency_conflict"):
        svc.configure_inventory_threshold(session, 1, 2, request(unit="g"))
    assert session.commit.call_count == 0
    seams["lock_configuration_ingredient"].assert_not_called()


def test_rollback_error_is_sanitized(harness):
    session, seams = harness
    seams["get_registered_command"].side_effect = OperationalError("private SQL", {}, Exception("private"))
    session.rollback.side_effect = OperationalError("private rollback", {}, Exception("private"))
    with pytest.raises(svc.InventoryThresholdConfigurationError) as failure:
        svc.configure_inventory_threshold(session, 1, 2, request())
    assert failure.value.code == "database_error"
    assert failure.value.__cause__ is None
    assert "private" not in str(failure.value)


def test_begin_error_is_sanitized(harness):
    session, seams = harness
    session.begin.side_effect = OperationalError("private SQL", {}, Exception("private"))
    with pytest.raises(svc.InventoryThresholdConfigurationError, match="database_error"):
        svc.configure_inventory_threshold(session, 1, 2, request())
    seams["lock_configuration_actor"].assert_not_called()
