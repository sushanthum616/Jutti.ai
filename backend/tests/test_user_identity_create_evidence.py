"""Pure evidence boundaries, without database, network or authorization runtime."""

import ast
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from types import MappingProxyType
from uuid import UUID
import unicodedata

import pytest

from app.schemas.user_identity import UserIdentityCreateRequest
from app.services.user_identity_create import (
    UserIdentityCreateEvidenceError, identity_create_request_fingerprint,
    match_identity_create_evidence,
)


KEY = UUID("da399d94-bbe6-4534-b935-07b5c383dc07")
OTHER_KEY = UUID("2f893c77-b595-443f-bbd7-1d2691b26398")
OPERATOR = " Operator ABC "
VECTOR = "752981144d42de70be26bb711235601b6a1fb8a96e0bf17ababbf7c5dcf00e56"


@pytest.fixture
def create_input():
    return {
        "command_ref": KEY, "user_id": 2, "issuer": "https://Example.test/Pool",
        "subject": "SubjectABC", "approval_ref": " Approval ABC ",
        "reason": " Reviewed Cafe\u0301 link \n",
    }


@pytest.fixture
def row(create_input):
    return {
        **create_input, "id": 3, "link_id": 4, "action": "create", "outcome": "applied",
        "expected_version": None, "previous_version": None, "previous_state": None,
        "resulting_version": 1, "resulting_state": "disabled",
        "previous_user_is_active": True, "resulting_user_is_active": True,
        "operator_ref": OPERATOR, "occurred_at": "2026-01-15T10:00:01-08:00",
        "request_fingerprint": VECTOR,
    }


def assert_safe(code, call):
    with pytest.raises(UserIdentityCreateEvidenceError) as caught:
        call()
    assert caught.value.code == code
    assert str(caught.value) == code
    assert caught.value.args == (code,)
    assert caught.value.__suppress_context__ is True
    assert caught.value.__cause__ is None


def test_fixed_vector_determinism_mapping_order_uuid_excluded(create_input, row):
    assert identity_create_request_fingerprint(OPERATOR, create_input) == VECTOR
    assert identity_create_request_fingerprint(OPERATOR, dict(reversed(list(create_input.items())))) == VECTOR
    assert identity_create_request_fingerprint(OPERATOR, UserIdentityCreateRequest(**create_input)) == VECTOR
    changed_key = {**create_input, "command_ref": OTHER_KEY}
    assert identity_create_request_fingerprint(OPERATOR, changed_key) == VECTOR
    assert match_identity_create_evidence(row, OPERATOR, create_input) is True
    assert match_identity_create_evidence(row, OPERATOR, changed_key) is False
    assert match_identity_create_evidence({**row, "command_ref": OTHER_KEY}, OPERATOR, create_input) is False


@pytest.mark.parametrize("field,value", [
    ("user_id", 3), ("issuer", "https://example.test/Pool"), ("subject", "subjectABC"),
    ("approval_ref", "Approval ABC"), ("reason", "Reviewed Cafe\u0301 link \n"),
    ("reason", " Reviewed Caf\u00e9 link \n"),
])
def test_every_request_payload_field_changes_digest_and_comparison(create_input, row, field, value):
    changed = {**create_input, field: value}
    assert identity_create_request_fingerprint(OPERATOR, changed) != VECTOR
    assert match_identity_create_evidence(row, OPERATOR, changed) is False
    changed_row = {**row, field: value}
    changed_row["request_fingerprint"] = identity_create_request_fingerprint(OPERATOR, changed)
    assert match_identity_create_evidence(changed_row, OPERATOR, create_input) is False


@pytest.mark.parametrize("operator", ["Operator ABC", " Operator abc ", " Operator ABC  ", "Op\u00e9", "Ope\u0301"])
def test_operator_exact_audit_input_changes_digest(create_input, row, operator):
    assert identity_create_request_fingerprint(operator, create_input) != VECTOR
    assert match_identity_create_evidence(row, operator, create_input) is False
    changed = {**row, "operator_ref": operator,
               "request_fingerprint": identity_create_request_fingerprint(operator, create_input)}
    assert match_identity_create_evidence(changed, OPERATOR, create_input) is False


def test_unicode_identity_and_audit_preserved(create_input):
    variants = [
        {**create_input, "subject": value}
        for value in ("Caf\u00e9", "Cafe\u0301", "CAF\u00c9")
    ]
    assert len({identity_create_request_fingerprint(OPERATOR, value) for value in variants}) == 3
    assert unicodedata.normalize("NFC", variants[1]["subject"]) == variants[0]["subject"]
    assert identity_create_request_fingerprint("X" * 255, create_input)
    assert identity_create_request_fingerprint("\u2003Operator\u2003", create_input)


@pytest.mark.parametrize("operator", [None, True, 1, b"actor", "", " \t\n", "\u2003", "X" * 256, "a\x00b", "\ud800"])
def test_invalid_operator_sanitized_on_both_functions(create_input, row, operator):
    for call in (
        lambda: identity_create_request_fingerprint(operator, create_input),
        lambda: match_identity_create_evidence(row, operator, create_input),
    ):
        assert_safe("identity_input_invalid", call)


@pytest.mark.parametrize("field,value", [
    ("user_id", True), ("user_id", 0), ("command_ref", KEY.hex),
    ("issuer", "bad issuer"), ("subject", ""), ("approval_ref", " "),
    ("reason", None), ("issuer", "\ud800"), ("subject", "\udfff"),
    ("approval_ref", "\ud800"), ("reason", "\ud800"),
])
def test_invalid_request_and_utf8_sanitized(create_input, row, field, value):
    invalid = {**create_input, field: value}
    for candidate in (
        invalid, UserIdentityCreateRequest.model_construct(**invalid),
        UserIdentityCreateRequest(**create_input).model_copy(update={field: value}),
    ):
        assert_safe("identity_input_invalid", lambda: identity_create_request_fingerprint(OPERATOR, candidate))
        assert_safe("identity_input_invalid", lambda: match_identity_create_evidence(row, OPERATOR, candidate))


@pytest.mark.parametrize("candidate", [None, 1, [], "secret", {"user_id": 2}])
def test_bad_request_shapes(create_input, row, candidate):
    assert_safe("identity_input_invalid", lambda: identity_create_request_fingerprint(OPERATOR, candidate))
    assert_safe("identity_input_invalid", lambda: match_identity_create_evidence(row, OPERATOR, candidate))


@pytest.mark.parametrize("field", ["token", "role", "authorized", "operator_ref", "expected_version", "action"])
def test_input_cannot_supply_security_or_lifecycle_fields(create_input, row, field):
    candidate = {**create_input, field: "private"}
    assert_safe("identity_input_invalid", lambda: identity_create_request_fingerprint(OPERATOR, candidate))
    assert_safe("identity_input_invalid", lambda: match_identity_create_evidence(row, OPERATOR, candidate))


@pytest.mark.parametrize("field,value", [
    ("request_fingerprint", "0" * 64), ("request_fingerprint", VECTOR.upper()),
    ("request_fingerprint", VECTOR + "\n"), ("request_fingerprint", None),
    ("request_fingerprint", 1), ("request_fingerprint", VECTOR.encode()),
    ("operator_ref", "Other actor"), ("reason", "different"),
    ("issuer", "\ud800"), ("operator_ref", "\ud800"), ("reason", "\ud800"),
    ("approval_ref", "\ud800"), ("subject", "\ud800"),
    ("action", "activate"), ("action", b"create"), ("outcome", "invalid"),
    ("id", True), ("link_id", "4"), ("resulting_version", 2),
    ("expected_version", 1), ("previous_version", 1), ("previous_state", "disabled"),
    ("resulting_state", "active"), ("resulting_user_is_active", False),
    ("previous_user_is_active", 1), ("occurred_at", 1), ("occurred_at", "bad"),
    ("command_ref", KEY.hex), ("user_id", None),
])
def test_corrupt_saved_evidence_safe_even_for_different_incoming_key(create_input, row, field, value):
    invalid = {**row, field: value}
    assert_safe("identity_evidence_inconsistent", lambda: match_identity_create_evidence(
        invalid, OPERATOR, {**create_input, "command_ref": OTHER_KEY},
    ))


def test_every_saved_field_required_including_nullables_and_no_extra_fields(create_input, row):
    for field in row:
        missing = {key: value for key, value in row.items() if key != field}
        assert_safe("identity_evidence_inconsistent", lambda: match_identity_create_evidence(missing, OPERATOR, create_input))
    for extra in ("event_id", "current", "token", "authorization_granted"):
        assert_safe("identity_evidence_inconsistent", lambda: match_identity_create_evidence(
            {**row, extra: 3}, OPERATOR, create_input,
        ))


@pytest.mark.parametrize("candidate", [None, 1, [], "secret", UserIdentityCreateRequest.model_construct()])
def test_saved_mapping_required(create_input, candidate):
    assert_safe("identity_evidence_inconsistent", lambda: match_identity_create_evidence(candidate, OPERATOR, create_input))


class BrokenMapping(Mapping):
    def __iter__(self):
        raise RuntimeError("sensitive mapping data")

    def __getitem__(self, key):
        raise RuntimeError("sensitive mapping data")

    def __len__(self):
        return 1


def test_saved_mapping_conversion_failure_sanitized(create_input):
    assert_safe("identity_evidence_inconsistent", lambda: match_identity_create_evidence(BrokenMapping(), OPERATOR, create_input))


@pytest.mark.parametrize("state", ["active", "disabled"])
@pytest.mark.parametrize("active", [True, False])
def test_valid_historical_no_change_shapes_do_not_change_digest(create_input, row, state, active):
    historical = {
        **row, "outcome": "no_change", "previous_version": 7, "resulting_version": 7,
        "previous_state": state, "resulting_state": state,
        "previous_user_is_active": active, "resulting_user_is_active": active,
        "id": 99, "link_id": 100, "occurred_at": "2030-01-01T00:00:00Z",
    }
    assert match_identity_create_evidence(historical, OPERATOR, create_input) is True
    applied = {**row, "previous_user_is_active": active, "resulting_user_is_active": active}
    assert match_identity_create_evidence(applied, OPERATOR, create_input) is True


@pytest.mark.parametrize("update", [
    {"previous_version": None}, {"previous_state": None}, {"resulting_version": 8},
    {"resulting_state": "disabled"}, {"resulting_user_is_active": False},
])
def test_invalid_no_change_saved_shapes(create_input, row, update):
    historical = {**row, "outcome": "no_change", "previous_version": 7, "resulting_version": 7,
                  "previous_state": "active", "resulting_state": "active", **update}
    assert_safe("identity_evidence_inconsistent", lambda: match_identity_create_evidence(historical, OPERATOR, create_input))


def test_lost_response_comparison_repeatable_and_inputs_never_mutated(create_input, row):
    before_request, before_row = deepcopy(create_input), deepcopy(row)
    frozen_request = UserIdentityCreateRequest(**create_input)
    for _ in range(3):
        assert match_identity_create_evidence(MappingProxyType(row), OPERATOR, frozen_request) is True
        assert identity_create_request_fingerprint(OPERATOR, create_input) == VECTOR
    assert create_input == before_request
    assert row == before_row
    assert frozen_request.model_dump() == before_request


def test_helper_imports_and_api_have_no_runtime_dependencies():
    import app.services.user_identity_create as module

    tree = ast.parse(Path(module.__file__).read_text())
    imported = {
        node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
    } | {
        alias.name for node in ast.walk(tree) if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert imported == {"collections.abc", "hashlib", "json", "re", "app.schemas.user_identity"}
    public_functions = {
        node.name for node in tree.body if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
    }
    assert public_functions == {"identity_create_request_fingerprint", "match_identity_create_evidence"}


def test_comparison_checks_fields_even_if_digests_collide(create_input, row, monkeypatch):
    import app.services.user_identity_create as module

    monkeypatch.setattr(module, "_fingerprint", lambda operator_ref, command: VECTOR)
    for field, value in (
        ("command_ref", OTHER_KEY), ("user_id", 3),
        ("issuer", "https://example.test/Pool"), ("subject", "Other"),
        ("approval_ref", "Other approval"), ("reason", "Other reason"),
    ):
        assert match_identity_create_evidence(row, OPERATOR, {**create_input, field: value}) is False
    assert match_identity_create_evidence(row, "Other operator", create_input) is False


def test_missing_fields_in_constructed_request_revalidated(create_input, row):
    for field in create_input:
        missing = {key: value for key, value in create_input.items() if key != field}
        for candidate in (missing, UserIdentityCreateRequest.model_construct(**missing)):
            assert_safe("identity_input_invalid", lambda: identity_create_request_fingerprint(OPERATOR, candidate))
            assert_safe("identity_input_invalid", lambda: match_identity_create_evidence(row, OPERATOR, candidate))
