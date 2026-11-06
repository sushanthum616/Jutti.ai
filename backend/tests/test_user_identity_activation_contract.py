"""Offline activation representations and exact historical evidence boundaries."""

from copy import deepcopy
from types import MappingProxyType
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas.user_identity import (
    UserIdentityActivateRequest, UserIdentityActivateReceipt, UserIdentityActivateResult,
)
from app.services.user_identity_activation_evidence import (
    UserIdentityActivateEvidenceError, identity_activate_request_fingerprint,
    match_identity_activate_evidence,
)

KEY = UUID("da399d94-bbe6-4534-b935-07b5c383dc07")
OTHER_KEY = UUID("2f893c77-b595-443f-bbd7-1d2691b26398")
OPERATOR = " Operator ABC "
VECTOR = "072dc12bb594de74d3b0d7e18e9611f4800ec8bbe8623d38761340a1209996a0"


@pytest.fixture
def command():
    return dict(command_ref=KEY, link_id=4, expected_version=7, user_id=2,
                issuer="https://Example.test/Pool", subject="SubjectABC",
                approval_ref=" Approval ABC ", reason=" Reviewed Cafe\u0301 link \n")


@pytest.fixture
def row(command):
    return dict(**command, id=3, action="activate", outcome="applied",
                previous_version=7, previous_state="disabled", resulting_version=8,
                resulting_state="active", previous_user_is_active=True,
                resulting_user_is_active=True, operator_ref=OPERATOR,
                occurred_at="2026-01-15T10:00:01-08:00", request_fingerprint=VECTOR)


def receipt(row):
    data = {k: v for k, v in row.items() if k not in ("id", "request_fingerprint")}
    return dict(event_id=row["id"], **data)


def assert_safe(code, call):
    with pytest.raises(UserIdentityActivateEvidenceError) as caught:
        call()
    assert caught.value.code == str(caught.value) == code
    assert caught.value.args == (code,)
    assert caught.value.__suppress_context__ is True
    assert caught.value.__cause__ is None


def test_fixed_vector_exact_mapping_order_and_uuid_separate(command, row):
    for candidate in (command, dict(reversed(list(command.items()))),
                      UserIdentityActivateRequest(**command)):
        assert identity_activate_request_fingerprint(OPERATOR, candidate) == VECTOR
        assert match_identity_activate_evidence(row, OPERATOR, candidate) is True
    different_key = {**command, "command_ref": OTHER_KEY}
    assert identity_activate_request_fingerprint(OPERATOR, different_key) == VECTOR
    assert match_identity_activate_evidence(row, OPERATOR, different_key) is False
    assert match_identity_activate_evidence({**row, "command_ref": OTHER_KEY}, OPERATOR, command) is False
    assert UserIdentityActivateRequest(**{**command, "command_ref": str(KEY).upper()}).command_ref == KEY


@pytest.mark.parametrize("field,value", [
    ("link_id", 5), ("expected_version", 8), ("user_id", 3),
    ("issuer", "https://example.test/Pool"), ("subject", "subjectABC"),
    ("subject", "Cafe\u0301"), ("subject", "Caf\u00e9"),
    ("approval_ref", "Approval ABC"), ("reason", " Reviewed Caf\u00e9 link \n"),
    ("reason", "Reviewed Cafe\u0301 link \n"),
])
def test_every_exact_input_field_changes_digest_and_match(command, row, field, value):
    changed = {**command, field: value}
    assert identity_activate_request_fingerprint(OPERATOR, changed) != VECTOR
    assert match_identity_activate_evidence(row, OPERATOR, changed) is False


@pytest.mark.parametrize("operator", ["Operator ABC", " Operator abc ", "Op\u00e9", "Ope\u0301"])
def test_exact_operator(command, row, operator):
    assert identity_activate_request_fingerprint(operator, command) != VECTOR
    assert match_identity_activate_evidence(row, operator, command) is False


@pytest.mark.parametrize("field,value", [
    ("link_id", True), ("link_id", "4"), ("link_id", 0), ("link_id", 2147483648),
    ("expected_version", False), ("expected_version", 0), ("expected_version", 7.0),
    ("user_id", True), ("command_ref", KEY.hex), ("command_ref", 1),
    ("issuer", "bad issuer"), ("issuer", "a\x00b"), ("subject", ""),
    ("approval_ref", " "), ("reason", None),
])
def test_strict_request_validation(command, row, field, value):
    invalid = {**command, field: value}
    with pytest.raises(ValidationError):
        UserIdentityActivateRequest(**invalid)
    for candidate in (invalid, UserIdentityActivateRequest.model_construct(**invalid),
                      UserIdentityActivateRequest(**command).model_copy(update={field: value})):
        assert_safe("identity_input_invalid", lambda: identity_activate_request_fingerprint(OPERATOR, candidate))
        assert_safe("identity_input_invalid", lambda: match_identity_activate_evidence(row, OPERATOR, candidate))


@pytest.mark.parametrize("extra", ["operator_ref", "authorized", "token", "action"])
def test_unknown_fields_in_raw_and_copied_models(command, row, extra):
    invalid = {**command, extra: "private"}
    with pytest.raises(ValidationError):
        UserIdentityActivateRequest(**invalid)
    copied = UserIdentityActivateRequest(**command).model_copy(update={extra: "private"})
    constructed = UserIdentityActivateRequest.model_construct(**command)
    constructed.__pydantic_extra__ = {extra: "private"}
    for candidate in (invalid, copied, constructed):
        assert_safe("identity_input_invalid", lambda: identity_activate_request_fingerprint(OPERATOR, candidate))
        assert_safe("identity_input_invalid", lambda: match_identity_activate_evidence(row, OPERATOR, candidate))


@pytest.mark.parametrize("operator", [None, True, 1, b"actor", "", " ", "x" * 256, "a\x00b", "\ud800"])
def test_invalid_operator_code_only(command, row, operator):
    assert_safe("identity_input_invalid", lambda: identity_activate_request_fingerprint(operator, command))
    assert_safe("identity_input_invalid", lambda: match_identity_activate_evidence(row, operator, command))


@pytest.mark.parametrize("field", ["issuer", "subject", "approval_ref", "reason"])
def test_invalid_utf8_code_only(command, row, field):
    assert_safe("identity_input_invalid", lambda: identity_activate_request_fingerprint(OPERATOR, {**command, field: "\ud800"}))
    assert_safe("identity_evidence_inconsistent", lambda: match_identity_activate_evidence({**row, field: "\ud800"}, OPERATOR, command))


@pytest.mark.parametrize("updates", [
    {"action": "create"}, {"action": b"activate"}, {"expected_version": 6},
    {"previous_version": None}, {"previous_state": None}, {"resulting_version": 7},
    {"resulting_state": "disabled"}, {"previous_state": "active"},
    {"previous_user_is_active": False}, {"resulting_user_is_active": False},
    {"previous_user_is_active": 1}, {"occurred_at": 1}, {"link_id": "4"},
])
def test_invalid_receipt_shape_and_saved_evidence(command, row, updates):
    with pytest.raises(ValidationError):
        UserIdentityActivateReceipt(**{**receipt(row), **updates})
    assert_safe("identity_evidence_inconsistent", lambda: match_identity_activate_evidence(
        {**row, **updates}, OPERATOR, {**command, "command_ref": OTHER_KEY}))


def test_no_change_active_only(command, row):
    no_change = {**row, "outcome": "no_change", "previous_state": "active", "resulting_version": 7}
    assert match_identity_activate_evidence(no_change, OPERATOR, command) is True
    for update in ({"previous_state": "disabled"}, {"resulting_version": 8}):
        with pytest.raises(ValidationError):
            UserIdentityActivateReceipt(**{**receipt(no_change), **update})


@pytest.mark.parametrize("field,value", [
    ("request_fingerprint", "0" * 64), ("request_fingerprint", VECTOR.upper()),
    ("request_fingerprint", VECTOR + "\n"), ("request_fingerprint", None),
    ("request_fingerprint", VECTOR.encode()), ("operator_ref", "Other"),
    ("reason", "Other"), ("approval_ref", "Other"), ("user_id", 9),
])
def test_saved_digest_validated_before_incoming_comparison(command, row, field, value):
    assert_safe("identity_evidence_inconsistent", lambda: match_identity_activate_evidence(
        {**row, field: value}, OPERATOR, {**command, "command_ref": OTHER_KEY}))


def test_missing_extra_and_bad_shapes(command, row):
    for field in row:
        missing = {k: v for k, v in row.items() if k != field}
        assert_safe("identity_evidence_inconsistent", lambda: match_identity_activate_evidence(missing, OPERATOR, command))
    for invalid in (None, [], "secret", {**row, "event_id": 3}, {**row, "authorized": True}):
        assert_safe("identity_evidence_inconsistent", lambda: match_identity_activate_evidence(invalid, OPERATOR, command))
    for field in command:
        missing = {k: v for k, v in command.items() if k != field}
        for invalid in (missing, UserIdentityActivateRequest.model_construct(**missing)):
            assert_safe("identity_input_invalid", lambda: identity_activate_request_fingerprint(OPERATOR, invalid))


def test_current_snapshot_monotonic_exact_identity_and_later_disable(command, row):
    current = dict(link_id=4, user_id=2, issuer=command["issuer"], subject=command["subject"],
                   state="active", lifecycle_version=8, user_is_active=False,
                   created_at="2026-01-15T18:00:00Z", updated_at="2026-01-15T18:00:01Z")
    assert UserIdentityActivateResult(receipt=receipt(row), current=current).current.user_is_active is False
    later = UserIdentityActivateResult(receipt=receipt(row), current={**current, "state": "disabled", "lifecycle_version": 9})
    assert later.current.state == "disabled"
    for update in ({"state": "disabled"}, {"lifecycle_version": 7}, {"link_id": 5},
                   {"user_id": 3}, {"issuer": command["issuer"].lower()}, {"subject": "subjectABC"}):
        with pytest.raises(ValidationError):
            UserIdentityActivateResult(receipt=receipt(row), current={**current, **update})


def test_comparison_checks_exact_fields_even_with_digest_collision(command, row, monkeypatch):
    import app.services.user_identity_activation_evidence as module
    monkeypatch.setattr(module, "_fingerprint", lambda operator, request: VECTOR)
    for field, value in (("command_ref", OTHER_KEY), ("link_id", 5), ("expected_version", 8),
                         ("user_id", 3), ("issuer", "Other"), ("subject", "Other"),
                         ("approval_ref", "Other"), ("reason", "Other")):
        assert match_identity_activate_evidence(row, OPERATOR, {**command, field: value}) is False
    assert match_identity_activate_evidence(row, "Other", command) is False


def test_repeatable_without_mutation(command, row):
    before = deepcopy((command, row))
    for _ in range(3):
        assert match_identity_activate_evidence(MappingProxyType(row), OPERATOR, UserIdentityActivateRequest(**command)) is True
    assert (command, row) == before


@pytest.mark.parametrize("field,value", [
    ("link_id", 5), ("expected_version", 8), ("user_id", 3),
    ("issuer", "Other"), ("subject", "Other"),
    ("approval_ref", "Other approval"), ("reason", "Other reason"),
])
def test_consistent_other_saved_command_is_nonmatch(command, row, field, value):
    other = {**command, field: value}
    changed = {**row, field: value,
               "request_fingerprint": identity_activate_request_fingerprint(OPERATOR, other)}
    if field == "expected_version":
        changed.update(previous_version=value, resulting_version=value + 1)
    assert match_identity_activate_evidence(changed, OPERATOR, command) is False


def test_consistent_other_saved_operator_is_nonmatch(command, row):
    changed = {**row, "operator_ref": "Other",
               "request_fingerprint": identity_activate_request_fingerprint("Other", command)}
    assert match_identity_activate_evidence(changed, OPERATOR, command) is False


def test_helper_has_only_pure_dependencies():
    import ast
    from pathlib import Path
    import app.services.user_identity_activation_evidence as module

    tree = ast.parse(Path(module.__file__).read_text())
    imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)} | {
        alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names
    }
    assert imported == {"collections.abc", "hashlib", "json", "re", "app.schemas.user_identity"}
    assert {node.name for node in tree.body if isinstance(node, ast.FunctionDef)
            and not node.name.startswith("_")} == {
                "identity_activate_request_fingerprint", "match_identity_activate_evidence"}
