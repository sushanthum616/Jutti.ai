"""The Square location projection uses only bounded synthetic diagnostic input."""
from dataclasses import FrozenInstanceError
import json
import socket

import pytest

from app.contracts.common import ContractViolation
from app.contracts.pos import ObjectKind, SourceScope, Support
from app.contracts.pos_snapshots import LocationObservation, parse_location_observation
from app.integrations.pos.boundary import AdapterError, AdapterErrorCode, ReadQuery
from app.integrations.pos.location_observations import (
    LocationObservationPreview,
    LocationObservationQuery,
)
from app.integrations.pos.square import PROFILE_ID, SquarePosAdapter
from app.integrations.pos.square_location_projection import (
    MAX_BYTES,
    SquareLocationDiagnostic,
    project_square_location_response,
)


SENTINEL = "SYNTHETIC-PRIVATE-MARKER"
FIELD_PATHS = (
    ("data",),
    ("data", "currentMerchant"),
    ("data", "currentMerchant", "mainLocation"),
    ("data", "currentMerchant", "id"),
    ("data", "currentMerchant", "mainLocation", "id"),
    ("data", "currentMerchant", "mainLocation", "name"),
    ("data", "currentMerchant", "mainLocation", "timezone"),
    ("data", "currentMerchant", "mainLocation", "currency"),
)
PROJECTION_MODULE = project_square_location_response.__module__


def scope(**changes):
    values = {
        "restaurant_id": 7,
        "provider": "square",
        "environment": "sandbox",
        "external_merchant_id": "fixture-merchant",
        "external_location_id": "fixture-location",
    }
    return SourceScope.model_validate(values | changes)


def response():
    return {
        "data": {
            "currentMerchant": {
                "id": "fixture-merchant",
                "mainLocation": {
                    "id": "fixture-location",
                    "name": "Synthetic Fixture Kitchen",
                    "timezone": "UTC",
                    "currency": "USD",
                },
            },
        },
    }


def node_at(document, path):
    for key in path:
        document = document[key]
    return document


def assert_rejected(payload, bound_scope, code):
    with pytest.raises(AdapterError) as caught:
        project_square_location_response(payload, bound_scope)
    error = caught.value
    assert error.code is AdapterErrorCode(code)
    assert error.args == (code,)
    assert str(error) == code
    assert SENTINEL not in repr(error)
    assert error.__cause__ is None and error.__context__ is None

    trace = error.__traceback__
    projection_frames = []
    while trace is not None:
        frame = trace.tb_frame
        if frame.f_globals["__name__"] == PROJECTION_MODULE:
            projection_frames.append(frame.f_locals)
        trace = trace.tb_next
    assert projection_frames
    for retained in projection_frames:
        assert all(value is not payload and value is not bound_scope
                   for value in retained.values() if value is not None)
        assert SENTINEL not in repr(retained)


@pytest.mark.parametrize("as_bytes", [False, True])
def test_projection_returns_exact_neutral_observation(as_bytes):
    expected_scope = scope()
    payload = json.dumps(response())
    result = project_square_location_response(
        payload.encode("utf-8") if as_bytes else payload, expected_scope
    )
    assert type(result) is SquareLocationDiagnostic
    assert type(result.observation) is LocationObservation
    assert result.observation.model_dump(mode="json") == {
        "identity": expected_scope.model_dump(mode="json") | {
            "object_kind": ObjectKind.LOCATION.value,
            "external_object_id": "fixture-location",
            "parent_object_id": None,
            "fact_subtype": None,
        },
        "name": "Synthetic Fixture Kitchen",
        "timezone": "UTC",
        "currency": "USD",
    }


def test_diagnostic_provenance_is_fixed_and_repr_omits_observation_values():
    result = project_square_location_response(json.dumps(response()), scope())
    assert result.origin == "UNVERIFIED"
    assert result.evidence == "DIAGNOSTIC_ONLY"
    for value in ("fixture-merchant", "fixture-location", "Synthetic Fixture Kitchen"):
        assert value not in repr(result)
    for field in ("observation", "origin", "evidence"):
        with pytest.raises(FrozenInstanceError):
            setattr(result, field, SENTINEL)
    for field in ("origin", "evidence"):
        with pytest.raises(TypeError):
            SquareLocationDiagnostic(result.observation, **{field: SENTINEL})


def test_local_restaurant_id_is_taken_from_caller_scope():
    payload = json.dumps(response())
    first = project_square_location_response(payload, scope())
    second = project_square_location_response(payload, scope(restaurant_id=8))
    assert first.observation.identity.restaurant_id == 7
    assert second.observation.identity == first.observation.identity.model_copy(
        update={"restaurant_id": 8}
    )
    assert second.origin == first.origin == "UNVERIFIED"
    assert second.evidence == first.evidence == "DIAGNOSTIC_ONLY"


@pytest.mark.parametrize("path", [(), *FIELD_PATHS[:3]], ids=[
    "root", "data", "merchant", "location",
])
def test_extra_fields_at_every_depth_are_rejected(path):
    document = response()
    node_at(document, path)[SENTINEL] = SENTINEL
    assert_rejected(json.dumps(document), scope(), "PRIVACY_BOUNDARY_REJECTED")


@pytest.mark.parametrize("errors", [[], None, SENTINEL, [{"message": SENTINEL}]])
def test_graphql_errors_key_always_rejects_data(errors):
    document = response() | {"errors": errors}
    assert_rejected(json.dumps(document), scope(), "PARTIAL_RESPONSE")


@pytest.mark.parametrize("path", FIELD_PATHS)
@pytest.mark.parametrize("problem", ["missing", "null", "wrong-scalar", "wrong-container"])
def test_required_fields_have_no_defaults(path, problem):
    document = response()
    parent = node_at(document, path[:-1])
    key = path[-1]
    if problem == "missing":
        del parent[key]
    else:
        parent[key] = {"null": None, "wrong-scalar": 123, "wrong-container": []}[problem]
    assert_rejected(json.dumps(document), scope(), "INVALID_RESPONSE")


@pytest.mark.parametrize(("path", "value"), [
    (FIELD_PATHS[3], ""),
    (FIELD_PATHS[4], "\ud800"),
    (FIELD_PATHS[5], " "),
    (FIELD_PATHS[5], "x" * 151),
    (FIELD_PATHS[5], "control\ncharacter"),
    (FIELD_PATHS[5], "\ud800"),
    (FIELD_PATHS[6], "Invalid/Timezone"),
    (FIELD_PATHS[7], "INVALID-CURRENCY"),
])
def test_invalid_required_values_are_rejected(path, value):
    document = response()
    node_at(document, path[:-1])[path[-1]] = value
    assert_rejected(json.dumps(document), scope(), "INVALID_RESPONSE")


@pytest.mark.parametrize("path", [FIELD_PATHS[3], FIELD_PATHS[4]])
@pytest.mark.parametrize("wrong_id", [SENTINEL, "invalid opaque id"])
def test_id_mismatch_is_a_source_conflict(path, wrong_id):
    document = response()
    node_at(document, path[:-1])[path[-1]] = wrong_id
    assert_rejected(json.dumps(document), scope(), "SOURCE_CONFLICT")


@pytest.mark.parametrize("token", [
    '"data":', '"currentMerchant":', '"mainLocation":', '"name":',
])
def test_duplicate_keys_are_rejected_at_every_depth(token):
    payload = json.dumps(response()).replace(token, f'{token} "{SENTINEL}", {token}', 1)
    assert_rejected(payload, scope(), "INVALID_RESPONSE")


@pytest.mark.parametrize("payload", [
    None,
    response(),
    bytearray(b"{}"),
    json.dumps(response()).encode("utf-16"),
    b"\xff",
    "\ud800",
    f'{{"data":"{SENTINEL}',
    '{"data": NaN}',
    '{"data": Infinity}',
    '{"data": -Infinity}',
    "[]",
    "null",
    "[" * 2048 + "0" + "]" * 2048,
])
def test_invalid_input_is_rejected_without_a_raw_exception(payload):
    assert_rejected(payload, scope(), "INVALID_RESPONSE")


@pytest.mark.parametrize("as_bytes", [False, True])
def test_payload_limit_counts_utf8_bytes_including_exact_boundary(as_bytes):
    assert MAX_BYTES == 256 * 1024
    document = response()
    node_at(document, FIELD_PATHS[2])["name"] = "Synthetic Fixture Kitchen é"
    payload = json.dumps(document, ensure_ascii=False)
    payload += " " * (MAX_BYTES - len(payload.encode("utf-8")))
    over_budget = payload + " "
    assert len(over_budget) == MAX_BYTES
    assert len(over_budget.encode("utf-8")) == MAX_BYTES + 1
    if as_bytes:
        payload, over_budget = payload.encode("utf-8"), over_budget.encode("utf-8")
    assert project_square_location_response(payload, scope()).observation.name.endswith("é")
    assert_rejected(over_budget, scope(), "CAPACITY_EXCEEDED")


@pytest.mark.parametrize("changes", [
    {"restaurant_id": True},
    {"restaurant_id": 0},
    {"restaurant_id": "7"},
    {"provider": SENTINEL},
    {"environment": SENTINEL},
    {"external_merchant_id": f"{SENTINEL} invalid"},
    {"external_location_id": f"{SENTINEL} invalid"},
    {"extra": SENTINEL},
])
def test_unvalidated_scope_copies_are_rejected(changes):
    assert_rejected(
        json.dumps(response()),
        scope().model_copy(update=changes),
        "INVALID_RESPONSE",
    )


def test_scope_requires_exact_type_exact_fields_and_no_pydantic_extras():
    class DerivedScope(SourceScope):
        pass

    missing_field = scope()
    del vars(missing_field)["restaurant_id"]
    retained_extra = scope()
    object.__setattr__(retained_extra, "__pydantic_extra__", {"extra": SENTINEL})

    for rejected in (
        scope().model_dump(),
        DerivedScope.model_validate(scope().model_dump()),
        missing_field,
        retained_extra,
    ):
        assert_rejected(json.dumps(response()), rejected, "INVALID_RESPONSE")


@pytest.mark.parametrize("provider, environment", [
    ("square", "production"),
    ("toast", "sandbox"),
    ("simulator", "simulated"),
])
def test_only_square_sandbox_scope_is_accepted(provider, environment):
    assert_rejected(
        json.dumps(response()), scope(provider=provider, environment=environment),
        "INVALID_RESPONSE",
    )


def test_diagnostic_wrapper_is_rejected_without_consuming_offline_read():
    diagnostic = project_square_location_response(json.dumps(response()), scope())
    with pytest.raises(ContractViolation, match="^location_observation_rejected$"):
        parse_location_observation(diagnostic)

    preview = LocationObservationPreview(LocationObservationQuery(
        scope=scope(), source_generation=1, profile_id="location-fixture-v1",
        evidence="OFFLINE_FIXTURE",
    ))
    handle = preview.issue()
    with pytest.raises(AdapterError, match="^INVALID_RESPONSE$"):
        preview.accept(handle, diagnostic)
    assert preview.has_active_read
    assert preview.issued_count == 1 and preview.accepted_count == 0
    assert preview.latest_observation is None
    assert preview.accept(handle, diagnostic.observation).accepted


def test_projection_does_not_connect_or_admit_square_locations(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Synthetic projection attempted network access")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    bound_scope = scope()
    adapter = SquarePosAdapter(bound_scope)
    before = adapter.get_capabilities(), adapter.verification_status()
    diagnostic = project_square_location_response(json.dumps(response()), bound_scope)
    assert diagnostic.observation.name == "Synthetic Fixture Kitchen"
    declaration, status = adapter.get_capabilities(), adapter.verification_status()
    assert (declaration, status) == before
    assert declaration.capabilities.locations is Support.UNVERIFIED
    assert not status.network_available and not status.live_admitted

    query = ReadQuery(
        scope=bound_scope, operation="locations", window_start="2026-12-08T00:00:00Z",
        window_end="2026-12-09T00:00:00Z", source_generation=1, profile_id=PROFILE_ID,
    )
    with pytest.raises(AdapterError, match="^SCHEMA_MISMATCH$"):
        adapter.read_page(query)
