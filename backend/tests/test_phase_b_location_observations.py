"""Behavioral location observation proof: offline only, no source freshness claim."""
from copy import copy, deepcopy
import json
import pickle
import socket

import pytest

from app.contracts.pos_snapshots import LocationObservation
from app.integrations.pos.boundary import AdapterError
from app.integrations.pos.location_observations import (
    LocationObservationPreview, LocationObservationQuery,
)


def query(**changes):
    values = dict(scope=dict(restaurant_id=1, provider="simulator",
        environment="simulated", external_merchant_id="merchant-a",
        external_location_id="location-a"), source_generation=1,
        profile_id="location-fixture-v1", evidence="SIMULATED")
    values.update(changes)
    return LocationObservationQuery.model_validate(values)


def observation(name="Harbor Fixture", **changes):
    identity = dict(query().scope.model_dump(), object_kind="restaurant_location",
                    external_object_id="location-a")
    values = dict(identity=identity, name=name, timezone="America/Los_Angeles",
                  currency="USD")
    values.update(changes)
    return values


def state(session):
    current = session.latest_observation
    return (session.issued_count, session.accepted_count, session.has_active_read,
            None if current is None else current.model_dump(mode="json"))


def test_accept_and_exact_replay_record_only_one_observation():
    session = LocationObservationPreview(query())
    handle = session.issue()
    first = session.accept(handle, observation())
    assert first.accepted and first.content_changed and not first.replay
    assert first.observations_accepted == 1
    before = state(session)
    repeated = session.accept(handle, observation())
    assert repeated.replay and not repeated.accepted and not repeated.content_changed
    assert state(session) == before


def test_replay_leaves_newer_pending_handle_active_and_usable():
    session = LocationObservationPreview(query())
    first = session.issue()
    session.accept(first, observation())
    second = session.issue()
    before = state(session)
    assert session.accept(first, observation()).replay
    assert state(session) == before and session.has_active_read
    assert session.accept(second, observation("Changed fixture")).content_changed


def test_changed_content_under_same_handle_is_conflict_with_no_state_change():
    session = LocationObservationPreview(query())
    handle = session.issue()
    session.accept(handle, observation())
    session.issue()
    before = state(session)
    with pytest.raises(AdapterError, match="SOURCE_CONFLICT"):
        session.accept(handle, observation("Different"))
    assert state(session) == before


def test_new_read_of_same_content_advances_observation_count_without_content_change():
    session = LocationObservationPreview(query())
    session.accept(session.issue(), observation())
    result = session.accept(session.issue(), observation())
    assert result.accepted and not result.content_changed and not result.replay
    assert result.observations_accepted == 2


def test_later_read_can_return_prior_values_without_claiming_fresher_source_state():
    session = LocationObservationPreview(query())
    session.accept(session.issue(), observation("Value A"))
    session.accept(session.issue(), observation("Value B"))
    result = session.accept(session.issue(), observation("Value A"))
    assert result.content_changed and session.latest_observation.name == "Value A"
    data = session.latest_observation.model_dump()
    assert set(data) == {"identity", "name", "timezone", "currency"}
    assert not hasattr(result, "source_fresh") and not hasattr(result, "coverage_complete")


def test_old_accepted_handle_cannot_restore_content_after_new_acceptance():
    session = LocationObservationPreview(query())
    first = session.issue()
    session.accept(first, observation("Before"))
    session.accept(session.issue(), observation("After"))
    before = state(session)
    with pytest.raises(AdapterError, match="CURSOR_REJECTED"):
        session.accept(first, observation("Before"))
    assert state(session) == before


@pytest.mark.parametrize("foreign", [None, {}, [], 1, True, "handle", object()])
def test_unknown_handle_does_not_consume_pending_read(foreign):
    session = LocationObservationPreview(query())
    handle = session.issue()
    before = state(session)
    with pytest.raises(AdapterError, match="CURSOR_REJECTED"):
        session.accept(foreign, observation())
    assert state(session) == before
    assert session.accept(handle, observation()).accepted


@pytest.mark.parametrize("duplicate", [copy, deepcopy])
def test_copied_handles_are_not_issued_handles(duplicate):
    session = LocationObservationPreview(query())
    handle = session.issue()
    before = state(session)
    with pytest.raises(AdapterError, match="CURSOR_REJECTED"):
        session.accept(duplicate(handle), observation())
    assert state(session) == before


def test_handle_cannot_be_serialized_and_repr_contains_no_observation_values():
    session = LocationObservationPreview(query())
    handle = session.issue()
    assert "merchant-a" not in repr(handle) and "location-a" not in repr(handle)
    with pytest.raises(TypeError):
        pickle.dumps(handle)


@pytest.mark.parametrize("changes", [
    {}, {"source_generation": 2}, {"profile_id": "other-profile"},
    {"scope": dict(query().scope.model_dump(), restaurant_id=2)},
])
def test_other_coordinator_handles_fail_even_with_matching_query(changes):
    first = LocationObservationPreview(query())
    second = LocationObservationPreview(query(**changes))
    handle = first.issue()
    second.issue()
    before = state(second)
    with pytest.raises(AdapterError, match="CURSOR_REJECTED"):
        second.accept(handle, observation())
    assert state(second) == before


def test_cancelled_late_response_and_repeated_cancellation_preserve_state():
    session = LocationObservationPreview(query())
    session.accept(session.issue(), observation())
    cancelled = session.issue()
    session.cancel(cancelled)
    active = session.issue()
    before = state(session)
    for call in [lambda: session.accept(cancelled, observation("Late")),
                 lambda: session.cancel(cancelled)]:
        with pytest.raises(AdapterError, match="CURSOR_REJECTED"):
            call()
        assert state(session) == before
    assert session.accept(active, observation("Next")).accepted


def test_cancelling_accepted_handle_cannot_erase_preview_or_active_read():
    session = LocationObservationPreview(query())
    accepted = session.issue()
    session.accept(accepted, observation())
    session.issue()
    before = state(session)
    with pytest.raises(AdapterError, match="CURSOR_REJECTED"):
        session.cancel(accepted)
    assert state(session) == before


def test_concurrent_issue_refused_until_active_read_accepted_or_cancelled():
    session = LocationObservationPreview(query())
    handle = session.issue()
    before = state(session)
    with pytest.raises(AdapterError, match="SOURCE_CONFLICT"):
        session.issue()
    assert state(session) == before
    session.cancel(handle)
    assert session.issue() is not handle


@pytest.mark.parametrize("bad", [
    None, {}, [], {"name": "PRIVATE-MARKER", "access_token": "PRIVATE-MARKER"},
    observation(currency=None),
    observation(source_updated_at="2026-12-08T00:00:00Z"),
    observation(revision={"source_version": "v1"}),
])
def test_invalid_observation_failure_is_atomic_and_retry_uses_same_handle(bad):
    session = LocationObservationPreview(query())
    session.accept(session.issue(), observation("Existing"))
    handle = session.issue()
    before = state(session)
    with pytest.raises(AdapterError, match="INVALID_RESPONSE") as caught:
        session.accept(handle, bad)
    assert caught.value.__context__ is None
    assert "PRIVATE-MARKER" not in repr(caught.value)
    assert state(session) == before
    assert session.accept(handle, observation("Valid retry")).accepted


def test_forged_or_unvalidated_model_is_revalidated_before_acceptance():
    session = LocationObservationPreview(query())
    handle = session.issue()
    invalid = LocationObservation.model_construct(**observation(currency="UNKNOWN"))
    before = state(session)
    with pytest.raises(AdapterError, match="INVALID_RESPONSE"):
        session.accept(handle, invalid)
    assert state(session) == before


@pytest.mark.parametrize("field,value", [
    ("restaurant_id", 2), ("external_merchant_id", "other-merchant"),
    ("external_location_id", "other-location"),
])
def test_cross_scope_observation_is_rejected_without_consuming_slot(field, value):
    session = LocationObservationPreview(query())
    handle = session.issue()
    bad = observation()
    bad["identity"][field] = value
    if field == "external_location_id":
        bad["identity"]["external_object_id"] = value
    before = state(session)
    with pytest.raises(AdapterError, match="SOURCE_CONFLICT"):
        session.accept(handle, bad)
    assert state(session) == before


def test_query_has_no_source_window_or_capability_activation_and_revalidates_copies():
    q = query()
    assert not hasattr(q, "window_start")
    assert q.key == query().key
    assert q.key != query(source_generation=2).key
    with pytest.raises(ValueError):
        LocationObservationQuery.model_validate(dict(q.model_dump(), window_start="2026-12-08T00:00:00Z"))
    with pytest.raises(AdapterError, match="INVALID_RESPONSE"):
        LocationObservationPreview(q.model_copy(update={"source_generation": True}))


@pytest.mark.parametrize("provider,environment,evidence,valid", [
    ("simulator", "simulated", "SIMULATED", True),
    ("simulator", "simulated", "OFFLINE_FIXTURE", False),
    ("square", "sandbox", "OFFLINE_FIXTURE", True),
    ("square", "sandbox", "SIMULATED", False),
    ("square", "sandbox", "LIVE_VERIFIED", False),
])
def test_fixture_labels_never_claim_live_provider_verification(provider, environment, evidence, valid):
    scope = dict(query().scope.model_dump(), provider=provider, environment=environment)
    if valid:
        assert query(scope=scope, evidence=evidence).evidence == evidence
    else:
        with pytest.raises(ValueError):
            query(scope=scope, evidence=evidence)


def test_capacity_includes_cancelled_reads_and_replays_remain_valid_at_limit():
    session = LocationObservationPreview(query())
    last = None
    for _ in range(999):
        handle = session.issue()
        session.cancel(handle)
    last = session.issue()
    session.accept(last, observation())
    assert session.issued_count == 1000
    before = state(session)
    with pytest.raises(AdapterError, match="CAPACITY_EXCEEDED"):
        session.issue()
    assert state(session) == before
    assert session.accept(last, observation()).replay


def test_accepted_input_and_returned_model_do_not_share_mutable_external_state():
    session = LocationObservationPreview(query())
    payload = observation()
    session.accept(session.issue(), payload)
    payload["name"] = "Caller changed dictionary"
    assert session.latest_observation.name == "Harbor Fixture"
    exported = session.latest_observation
    object.__setattr__(exported, "name", "Tampered returned model")
    assert session.latest_observation.name == "Harbor Fixture"


def test_preview_requires_no_socket_or_business_writer(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("No network permitted")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    session = LocationObservationPreview(query())
    receipt = session.accept(session.issue(), observation())
    assert receipt.accepted
    assert not hasattr(session, "checkpoint")
    assert not hasattr(receipt, "stock_quantity") and not hasattr(receipt, "revenue")
    assert "source_updated_at" not in json.dumps(session.latest_observation.model_dump(mode="json"))


@pytest.mark.parametrize("nested", [False, True])
def test_query_models_cannot_silently_drop_retained_unknown_fields(nested):
    q = query()
    if nested:
        forged_scope = q.scope.model_copy(update={"access_token": "PRIVATE-MARKER"})
        forged = q.model_copy(update={"scope": forged_scope})
    else:
        forged = q.model_copy(update={"access_token": "PRIVATE-MARKER"})
    with pytest.raises(AdapterError, match="INVALID_RESPONSE") as caught:
        LocationObservationPreview(forged)
    assert caught.value.__context__ is None
    assert "PRIVATE-MARKER" not in repr(caught.value)


@pytest.mark.parametrize("nested", [False, True])
def test_rejected_retained_sensitive_model_fields_preserve_active_read(nested):
    session = LocationObservationPreview(query())
    handle = session.issue()
    original = LocationObservation.model_validate(observation())
    if nested:
        original = original.model_copy(update={"identity": original.identity.model_copy(
            update={"access_token": "PRIVATE-MARKER"})})
    else:
        original = original.model_copy(update={"access_token": "PRIVATE-MARKER"})
    before = state(session)
    with pytest.raises(AdapterError, match="INVALID_RESPONSE") as caught:
        session.accept(handle, original)
    assert caught.value.__context__ is None
    assert "PRIVATE-MARKER" not in repr(caught.value)
    assert state(session) == before
    assert session.accept(handle, observation()).accepted
