"""Pure location-reference contract checks; no provider, database or credentials."""
from copy import deepcopy
import json
import socket

import pytest
from pydantic import ValidationError

from app.contracts.common import ContractViolation
from app.contracts.pos import (
    ObjectKind, PosFact, SourceIdentity, SourceRevision, parse_pos_record,
)
from app.contracts.pos_snapshots import (
    LocationObservation, location_observation_fingerprint, parse_location_observation,
)


def payload():
    return {
        "identity": {
            "restaurant_id": 1,
            "provider": "simulator",
            "environment": "simulated",
            "external_merchant_id": "merchant-observation",
            "external_location_id": "location-observation",
            "object_kind": "restaurant_location",
            "external_object_id": "location-observation",
        },
        "name": "Synthetic Harbor Kitchen",
        "timezone": "America/Los_Angeles",
        "currency": "USD",
    }


def rejected(value):
    with pytest.raises(ContractViolation) as caught:
        parse_location_observation(value)
    assert str(caught.value) == "location_observation_rejected"
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert "SANITIZED" not in repr(caught.value)


def test_reference_content_round_trips_without_any_source_revision():
    observation = parse_location_observation(payload())
    assert not isinstance(observation, PosFact)
    assert set(type(observation).model_fields) == {"identity", "name", "timezone", "currency"}
    assert parse_location_observation(observation) == observation
    assert parse_location_observation(json.loads(observation.model_dump_json())) == observation
    assert observation.identity.object_kind == ObjectKind.LOCATION
    assert not hasattr(observation, "revision")


def test_reference_observation_is_not_an_independently_revisioned_location():
    observation = parse_location_observation(payload())
    with pytest.raises(ContractViolation):
        parse_pos_record(ObjectKind.LOCATION, observation)
    with pytest.raises(ValidationError):
        SourceRevision(source_version=None, comparable_sequence=None)


@pytest.mark.parametrize("kind", [
    "catalog_category", "catalog_item", "catalog_variant", "modifier",
    "external_order", "external_order_line", "transaction_fact", "refund_void_fact",
])
def test_only_location_object_kind_is_accepted(kind):
    value = payload()
    value["identity"]["object_kind"] = kind
    if kind == "external_order_line":
        value["identity"]["parent_object_id"] = "order-synthetic"
    if kind == "refund_void_fact":
        value["identity"]["fact_subtype"] = "refund"
    rejected(value)


@pytest.mark.parametrize("change", [
    {"external_object_id": "different-location"},
    {"parent_object_id": "unexpected-parent"},
    {"fact_subtype": "refund"},
    {"restaurant_id": True},
    {"restaurant_id": 0},
    {"restaurant_id": 2147483648},
    {"external_merchant_id": ""},
    {"external_merchant_id": "bad id"},
    {"external_location_id": None},
    {"external_object_id": 1},
    {"provider": "unknown"},
    {"provider": "simulator", "environment": "sandbox"},
    {"provider": "square", "environment": "simulated"},
])
def test_invalid_identity_scope_or_location_binding_is_refused(change):
    value = payload()
    value["identity"].update(change)
    rejected(value)


@pytest.mark.parametrize("field", [
    "restaurant_id", "provider", "environment", "external_merchant_id",
    "external_location_id", "object_kind", "external_object_id",
])
def test_required_identity_fields_cannot_be_omitted(field):
    value = payload()
    value["identity"].pop(field)
    rejected(value)


@pytest.mark.parametrize("field", ["identity", "name", "timezone", "currency"])
@pytest.mark.parametrize("replacement", ["missing", None])
def test_all_reference_values_are_required(field, replacement):
    value = payload()
    if replacement == "missing":
        value.pop(field)
    else:
        value[field] = replacement
    rejected(value)


@pytest.mark.parametrize("field,bad", [
    ("name", ""), ("name", " "), ("name", "\nSANITIZED"),
    ("name", "x" * 151), ("name", 123), ("name", True),
    ("timezone", ""), ("timezone", "Unknown/Nowhere"),
    ("timezone", " " * 65), ("timezone", 123),
    ("currency", "usd"), ("currency", "ZZZ"), ("currency", "USD "),
    ("currency", 123), ("currency", True),
])
def test_reference_values_use_existing_bounded_validation(field, bad):
    value = payload()
    value[field] = bad
    rejected(value)


@pytest.mark.parametrize("field", [
    "customer", "customer_email", "customer_phone", "delivery_address",
    "card_number", "last4Digits", "bank_account_number", "employee_salary",
    "notes", "metadata", "raw_payload", "authorization", "access_token",
    "revision", "source_updated_at", "source_version", "comparable_sequence",
    "updated_at", "created_at", "observed_at",
])
@pytest.mark.parametrize("nested", [False, True])
def test_unknown_sensitive_and_revision_fields_are_never_silently_dropped(field, nested):
    value = payload()
    target = value["identity"] if nested else value
    target[field] = "SANITIZED-REJECTED-VALUE"
    rejected(value)


@pytest.mark.parametrize("value", [None, [], "SANITIZED", 1, True])
def test_non_record_payloads_have_only_a_safe_error(value):
    rejected(value)


def test_model_copy_with_invalid_fields_is_revalidated():
    original = parse_location_observation(payload())
    rejected(original.model_copy(update={"currency": "SANITIZED"}))
    rejected(original.model_copy(update={"identity": {"restaurant_id": True}}))


def test_constructed_unvalidated_models_and_nested_identity_are_revalidated():
    value = payload()
    value["currency"] = "SANITIZED"
    rejected(LocationObservation.model_construct(**value))
    forged_identity = SourceIdentity.model_construct(
        **dict(payload()["identity"], restaurant_id=True)
    )
    value = payload()
    value["identity"] = forged_identity
    rejected(LocationObservation.model_construct(**value))


def test_model_with_retained_unrelated_fields_cannot_pass_parser():
    class ExtendedObservation(LocationObservation):
        notes: str
    extended = ExtendedObservation(**payload(), notes="SANITIZED-REJECTED-VALUE")
    rejected(extended)


def test_fingerprint_is_deterministic_for_model_json_and_key_order():
    value = payload()
    observation = parse_location_observation(value)
    reordered = dict(reversed(list(value.items())))
    reordered["identity"] = dict(reversed(list(value["identity"].items())))
    expected = location_observation_fingerprint(observation)
    assert len(expected) == 64
    assert location_observation_fingerprint(reordered) == expected
    assert location_observation_fingerprint(json.loads(observation.model_dump_json())) == expected


@pytest.mark.parametrize("field,change", [
    ("restaurant_id", 2),
    ("provider", "square"),
    ("environment", "production"),
    ("external_merchant_id", "other-merchant"),
    ("external_location_id", "other-location"),
])
def test_content_digest_preserves_every_source_scope_dimension(field, change):
    original = payload()
    value = deepcopy(original)
    if field == "provider":
        value["identity"].update(provider="square", environment="sandbox")
    elif field == "environment":
        original["identity"].update(provider="square", environment="sandbox")
        value = deepcopy(original)
        value["identity"][field] = change
    elif field == "external_location_id":
        value["identity"].update(external_location_id=change, external_object_id=change)
    else:
        value["identity"][field] = change
    assert location_observation_fingerprint(original) != location_observation_fingerprint(value)


@pytest.mark.parametrize("field,change", [
    ("name", "Synthetic New Restaurant Name"),
    ("timezone", "UTC"),
    ("currency", "CAD"),
])
def test_changed_allowlisted_content_has_different_digest_without_implying_newer_source(field, change):
    original = payload()
    value = dict(original, **{field: change})
    assert location_observation_fingerprint(original) != location_observation_fingerprint(value)


def test_fingerprint_revalidates_forged_content_and_needs_no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Observation contract cannot use a network")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    assert len(location_observation_fingerprint(payload())) == 64
    forged = parse_location_observation(payload()).model_copy(update={"currency": "SANITIZED"})
    with pytest.raises(ContractViolation) as caught:
        location_observation_fingerprint(forged)
    assert str(caught.value) == "location_observation_rejected"
    assert caught.value.__context__ is None
    assert "SANITIZED" not in repr(caught.value)


def test_observations_are_frozen_values():
    observation = parse_location_observation(payload())
    with pytest.raises(ValidationError):
        observation.currency = "CAD"


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("field", ["notes", "access_token"])
def test_retained_model_copy_unknown_fields_are_rejected_before_serialization(nested, field):
    original = parse_location_observation(payload())
    if nested:
        identity = original.identity.model_copy(update={field: "SANITIZED-REJECTED-VALUE"})
        forged = original.model_copy(update={"identity": identity})
    else:
        forged = original.model_copy(update={field: "SANITIZED-REJECTED-VALUE"})
    rejected(forged)
    with pytest.raises(ContractViolation) as caught:
        location_observation_fingerprint(forged)
    assert caught.value.__context__ is None
    assert "SANITIZED" not in repr(caught.value)


def test_nested_identity_subclass_cannot_hide_sensitive_fields_when_dumped():
    class ExtendedIdentity(SourceIdentity):
        notes: str
    identity = ExtendedIdentity(**payload()["identity"], notes="SANITIZED-REJECTED-VALUE")
    for value in [dict(payload(), identity=identity),
                  LocationObservation.model_construct(**dict(payload(), identity=identity))]:
        rejected(value)


@pytest.mark.parametrize("nested", [False, True])
def test_tampered_pydantic_extra_state_is_rejected(nested):
    original = parse_location_observation(payload())
    target = original.identity if nested else original
    object.__setattr__(target, "__pydantic_extra__", {"access_token": "SANITIZED"})
    rejected(original)
