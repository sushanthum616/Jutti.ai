"""Identity representation boundaries; no database, network or auth runtime."""

from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import ast
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas import (
    UserIdentityCreateRequest, UserIdentityCreateReceipt,
    UserIdentitySnapshot, UserIdentityCreateResult,
)


KEY = UUID("da399d94-bbe6-4534-b935-07b5c383dc07")
MODELS = (UserIdentityCreateRequest, UserIdentityCreateReceipt, UserIdentitySnapshot)


@pytest.fixture
def sources():
    target = {"user_id": 2, "issuer": "https://Example.test/Pool", "subject": "SubjectABC"}
    audit = {"approval_ref": " Approval ABC ", "reason": " Reviewed Cafe\u0301 link \n"}
    request = {**target, **audit, "command_ref": KEY}
    receipt = {
        **request, "event_id": 3, "link_id": 4, "action": "create", "outcome": "applied",
        "expected_version": None, "previous_version": None, "previous_state": None,
        "resulting_version": 1, "resulting_state": "disabled",
        "previous_user_is_active": True, "resulting_user_is_active": True,
        "operator_ref": " Operator ABC ", "occurred_at": "2026-01-15T10:00:01-08:00",
    }
    snapshot = {
        **target, "link_id": 4, "state": "disabled", "lifecycle_version": 1,
        "user_is_active": True, "created_at": "2026-01-15T18:00:01Z",
        "updated_at": "2026-01-15T18:00:01Z",
    }
    return request, receipt, snapshot


def no_change(receipt, state="active", version=5):
    return {**receipt, "outcome": "no_change", "previous_version": version,
            "previous_state": state, "resulting_version": version, "resulting_state": state}


def test_public_exports_and_no_runtime_imports():
    import app.schemas as schemas
    import app.schemas.user_identity as module

    for model in (*MODELS, UserIdentityCreateResult):
        assert getattr(schemas, model.__name__) is getattr(module, model.__name__)
        assert model.__name__ in schemas.__all__
    tree = ast.parse(Path(module.__file__).read_text())
    imports = [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert set(imports) <= {"datetime", "typing", "uuid", "pydantic", "app.schemas.ingredient"}
    assert not any(isinstance(node, ast.Import) for node in ast.walk(tree))


@pytest.mark.parametrize("value", [KEY, str(KEY), str(KEY).upper()])
def test_explicit_uuid_and_text_preserved(sources, value):
    for model, source in zip(MODELS[:2], sources[:2]):
        data = {**source, "command_ref": value}
        before = deepcopy(data)
        instance = model.model_validate(data)
        assert data == before
        assert instance.command_ref == KEY
        for field in ("issuer", "subject", "approval_ref", "reason"):
            assert getattr(instance, field) == data[field]
        assert instance.model_dump(mode="json")["command_ref"] == str(KEY)


@pytest.mark.parametrize("value", [None, True, 1, "bad", KEY.bytes, KEY.hex,
    "{" + str(KEY) + "}", "urn:uuid:" + str(KEY), " " + str(KEY), str(KEY) + " "])
def test_uuid_rejects_implicit_representations(sources, value):
    for model, source in zip(MODELS[:2], sources[:2]):
        with pytest.raises(ValidationError):
            model(**{**source, "command_ref": value})


@pytest.mark.parametrize("value", [0, -1, 2147483648, True, False, 1.0, "1", Decimal("1"), None])
def test_ids_and_versions_are_strict_pg_positive_integers(sources, value):
    fields = (("user_id",), ("event_id", "link_id", "user_id", "resulting_version"),
              ("link_id", "user_id", "lifecycle_version"))
    for model, source, names in zip(MODELS, sources, fields):
        for field in names:
            with pytest.raises(ValidationError):
                model(**{**source, field: value})
    with pytest.raises(ValidationError):
        UserIdentityCreateReceipt(**{**no_change(sources[1]), "previous_version": value})


@pytest.mark.parametrize("value", [1, 2147483647])
def test_pg_identifier_and_version_edges(sources, value):
    assert UserIdentityCreateRequest(**{**sources[0], "user_id": value}).user_id == value
    data = {**no_change(sources[1], version=value), "event_id": value, "link_id": value, "user_id": value}
    assert UserIdentityCreateReceipt(**data).previous_version == value
    assert UserIdentitySnapshot(**{**sources[2], "lifecycle_version": value}).lifecycle_version == value


@pytest.mark.parametrize("field", ["issuer", "subject", "approval_ref", "reason", "operator_ref"])
@pytest.mark.parametrize("value", [None, True, 1, b"text", "", " \t\n", "\u2003"])
def test_text_strict_nonempty_nonblank(sources, field, value):
    for model, source in zip(MODELS, sources):
        if field in source:
            with pytest.raises(ValidationError):
                model(**{**source, field: value})


@pytest.mark.parametrize("field,limit", [("issuer", 512), ("subject", 128),
    ("approval_ref", 255), ("operator_ref", 255), ("reason", 500)])
def test_text_length_boundaries(sources, field, limit):
    for model, source in zip(MODELS, sources):
        if field in source:
            assert getattr(model(**{**source, field: "X" * limit}), field) == "X" * limit
            with pytest.raises(ValidationError):
                model(**{**source, field: "X" * (limit + 1)})


@pytest.mark.parametrize("value", [" leading", "trailing ", "in side", "in\ttab", "in\nline", "in\u2003side"])
def test_identity_rejects_any_whitespace(sources, value):
    for model, source in zip(MODELS, sources):
        for field in ("issuer", "subject"):
            with pytest.raises(ValidationError):
                model(**{**source, field: value})


@pytest.mark.parametrize("value", [0, 1, "true", "false", None, b"true"])
def test_activity_booleans_are_strict(sources, value):
    for model, source, fields in [
        (UserIdentityCreateReceipt, sources[1], ("previous_user_is_active", "resulting_user_is_active")),
        (UserIdentitySnapshot, sources[2], ("user_is_active",)),
    ]:
        for field in fields:
            with pytest.raises(ValidationError):
                model(**{**source, field: value})


@pytest.mark.parametrize("field", ["operator_ref", "role", "restaurant_id", "email", "token",
    "access_token", "action", "expected_version", "authorized", "state", "request_fingerprint"])
def test_request_rejects_security_and_lifecycle_overrides(sources, field):
    with pytest.raises(ValidationError):
        UserIdentityCreateRequest(**{**sources[0], field: 1})


def test_all_fields_required_including_nullable_and_nested_fields(sources):
    for model, source in zip(MODELS, sources):
        for field in source:
            with pytest.raises(ValidationError):
                model(**{key: value for key, value in source.items() if key != field})
    for source in [{"receipt": sources[1]}, {"current": sources[2]}]:
        with pytest.raises(ValidationError):
            UserIdentityCreateResult(**source)


@pytest.mark.parametrize("state", ["active", "disabled"])
@pytest.mark.parametrize("active", [True, False])
def test_valid_applied_and_no_change_shapes(sources, state, active):
    receipt = {**sources[1], "previous_user_is_active": active, "resulting_user_is_active": active}
    assert UserIdentityCreateReceipt(**receipt).outcome == "applied"
    assert UserIdentityCreateReceipt(**no_change(receipt, state)).resulting_state == state


@pytest.mark.parametrize("update", [
    {"expected_version": 1}, {"previous_version": 1}, {"previous_state": "disabled"},
    {"resulting_version": 2}, {"resulting_state": "active"}, {"resulting_user_is_active": False},
    {"action": "activate"}, {"outcome": "Applied"}, {"resulting_state": "Disabled"},
])
def test_applied_rejects_invalid_creation_shapes(sources, update):
    with pytest.raises(ValidationError):
        UserIdentityCreateReceipt(**{**sources[1], **update})


@pytest.mark.parametrize("update", [
    {"previous_version": None}, {"previous_state": None}, {"resulting_version": 6},
    {"resulting_state": "disabled"}, {"resulting_user_is_active": False},
    {"previous_state": "ACTIVE"}, {"expected_version": 5},
])
def test_no_change_rejects_missing_or_changed_observed_state(sources, update):
    with pytest.raises(ValidationError):
        UserIdentityCreateReceipt(**{**no_change(sources[1]), **update})


@pytest.mark.parametrize("value", ["2026-01-15T10:00:01-08:00", "2026-01-15T23:30:01+05:30",
    datetime(2026, 1, 15, 10, 0, 1, tzinfo=timezone(timedelta(hours=-8)))])
def test_explicit_timestamps_normalize_to_utc(sources, value):
    for model, source, fields in [(MODELS[1], sources[1], ("occurred_at",)),
        (MODELS[2], sources[2], ("created_at", "updated_at"))]:
        for field in fields:
            timestamp = getattr(model(**{**source, field: value}), field)
            assert timestamp == datetime(2026, 1, 15, 18, 0, 1, tzinfo=timezone.utc)
            assert timestamp.tzinfo is timezone.utc


@pytest.mark.parametrize("value", ["2026-01-15", "2026-01-15T18:00:00", "2026-01-15 18:00:00Z",
    datetime(2026, 1, 15), date(2026, 1, 15), 1768492800, 1768492800.0,
    Decimal("1768492800"), "1768492800", True, None, b"2026-01-15T18:00:00Z", "badTtime"])
def test_timestamps_reject_numeric_naive_and_implicit_values(sources, value):
    for model, source, fields in [(MODELS[1], sources[1], ("occurred_at",)),
        (MODELS[2], sources[2], ("created_at", "updated_at"))]:
        for field in fields:
            with pytest.raises(ValidationError):
                model(**{**source, field: value})


@pytest.mark.parametrize("field,value", [("link_id", 5), ("user_id", 3),
    ("issuer", "https://example.test/Pool"), ("subject", "subjectABC"),
    ("lifecycle_version", 4), ("state", "disabled")])
def test_combined_target_old_version_and_equal_version_state_mismatch(sources, field, value):
    current = {**sources[2], "lifecycle_version": 5, "state": "active", field: value}
    with pytest.raises(ValidationError):
        UserIdentityCreateResult(receipt=no_change(sources[1]), current=current)


@pytest.mark.parametrize("state", ["active", "disabled"])
def test_old_create_receipt_allows_newer_lifecycle_decisions(sources, state):
    result = UserIdentityCreateResult(receipt=sources[1],
        current={**sources[2], "lifecycle_version": 7, "state": state, "user_is_active": False})
    assert result.receipt.resulting_state == "disabled"
    assert result.current.state == state


def test_current_user_activity_and_timestamps_have_no_unjustified_coupling(sources):
    result = UserIdentityCreateResult(receipt={**sources[1], "occurred_at": "2030-01-01T00:00:00Z"},
        current={**sources[2], "user_is_active": False})
    assert result.current.lifecycle_version == result.receipt.resulting_version
    assert result.current.user_is_active != result.receipt.resulting_user_is_active
    assert result.receipt.occurred_at > result.current.updated_at
    UserIdentityCreateResult(receipt=no_change(sources[1], "disabled", 1), current=sources[2])


def test_frozen_models_roundtrip_and_revalidate_bypassed_instances(sources):
    instances = [model(**source) for model, source in zip(MODELS, sources)]
    instances.append(UserIdentityCreateResult(receipt=instances[1], current=instances[2]))
    for instance in instances:
        assert type(instance).model_validate_json(instance.model_dump_json()) == instance
        with pytest.raises(ValidationError):
            setattr(instance, next(iter(type(instance).model_fields)), None)
    for model, source, update in [
        (MODELS[0], sources[0], {"user_id": True}),
        (MODELS[0], sources[0], {"command_ref": KEY.hex}),
        (MODELS[1], sources[1], {"resulting_state": "active"}),
        (MODELS[1], sources[1], {"occurred_at": datetime(2026, 1, 15)}),
        (MODELS[2], sources[2], {"user_is_active": 1}),
    ]:
        for invalid in [model(**source).model_copy(update=update), model.model_construct(**{**source, **update})]:
            with pytest.raises(ValidationError):
                model.model_validate(invalid)
            if model is MODELS[1]:
                with pytest.raises(ValidationError):
                    UserIdentityCreateResult(receipt=invalid, current=sources[2])
            if model is MODELS[2]:
                with pytest.raises(ValidationError):
                    UserIdentityCreateResult(receipt=sources[1], current=invalid)
    for invalid in [instances[3].model_copy(update={"current": instances[2].model_copy(update={"link_id": 5})}),
        UserIdentityCreateResult.model_construct(receipt=instances[1], current=instances[2].model_copy(update={"link_id": 5}))]:
        with pytest.raises(ValidationError):
            UserIdentityCreateResult.model_validate(invalid)


@pytest.mark.parametrize("value", [True, 1.0, "1", None])
def test_json_identifiers_and_booleans_stay_strict(sources, value):
    for model, source in zip(MODELS, sources):
        wire = model(**source).model_dump(mode="json")
        with pytest.raises(ValidationError):
            model.model_validate_json(json.dumps({**wire, "user_id": value}))
    wire = UserIdentitySnapshot(**sources[2]).model_dump(mode="json")
    if value is not True:
        with pytest.raises(ValidationError):
            UserIdentitySnapshot.model_validate_json(json.dumps({**wire, "user_is_active": value}))


@pytest.mark.parametrize("value", ["Active", " disabled ", "unknown", True, None, b"active"])
def test_states_require_exact_vocabulary(sources, value):
    for model, source, field in [
        (MODELS[1], sources[1], "resulting_state"),
        (MODELS[1], no_change(sources[1]), "previous_state"),
        (MODELS[2], sources[2], "state"),
    ]:
        with pytest.raises(ValidationError):
            model(**{**source, field: value})


@pytest.mark.parametrize("field,value", [("action", "disable"), ("action", b"create"),
    ("outcome", "NO_CHANGE"), ("outcome", b"applied"), ("expected_version", True)])
def test_receipt_requires_exact_create_action_outcome_and_null_expected_version(sources, field, value):
    with pytest.raises(ValidationError):
        UserIdentityCreateReceipt(**{**sources[1], field: value})


def test_all_models_forbid_unrecorded_fields(sources):
    for model, source in zip(MODELS, sources):
        with pytest.raises(ValidationError):
            model(**{**source, "authorization_granted": True})
    with pytest.raises(ValidationError):
        UserIdentityCreateResult(receipt=sources[1], current=sources[2], replay_success=True)


def test_nested_construct_missing_required_recorded_values_revalidated(sources):
    for model, source, field, outer_field in [
        (MODELS[1], sources[1], "previous_version", "receipt"),
        (MODELS[2], sources[2], "user_is_active", "current"),
    ]:
        invalid = model.model_construct(**{key: value for key, value in source.items() if key != field})
        data = {"receipt": sources[1], "current": sources[2], outer_field: invalid}
        with pytest.raises(ValidationError):
            UserIdentityCreateResult(**data)


@pytest.mark.parametrize("field", ["issuer", "subject", "operator_ref", "approval_ref", "reason"])
def test_text_rejects_postgresql_null_characters(sources, field):
    for model, source in zip(MODELS, sources):
        if field in source:
            with pytest.raises(ValidationError):
                model(**{**source, field: "before\x00after"})
