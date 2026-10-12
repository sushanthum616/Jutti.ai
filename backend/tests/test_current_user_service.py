"""Resolver scalar reads and failures; no engines or connections are created."""
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session

from app.core.cognito_token_verifier import VerifiedCognitoIdentity
from app.models.user import User
from app.repositories.current_user import get_current_user_rows
from app.services.current_user import (
    CurrentUserAccessDenied, CurrentUserInconsistent, CurrentUserInputError,
    CurrentUserSessionError, CurrentUserUnavailable, resolve_current_user,
)

IDENTITY = VerifiedCognitoIdentity("https://synthetic.example/pool", "SyntheticSubject")
STAMP = datetime(2026, 10, 1, tzinfo=timezone.utc)


def fact(**changes):
    row = dict(link_id=7, link_user_id=1, issuer=IDENTITY.issuer, subject=IDENTITY.subject,
               state="active", lifecycle_version=1, created_at=STAMP, updated_at=STAMP,
               user_id=1, user_restaurant_id=2, user_name=" Alice ", role="manager",
               user_is_active=True, restaurant_id=2, restaurant_name=" Cafe ",
               currency="USD", timezone="UTC")
    row.update(changes)
    return row


def session_for(rows, *, execute_error=False, iteration_error=False):
    session = Mock(spec=Session)
    session.in_transaction.return_value = False
    session.get_bind.return_value = Mock(spec=Engine)
    session.new, session.dirty, session.deleted = set(), set(), set()
    session.suppressed = False
    session.statements = []

    @contextmanager
    def suppress():
        assert not session.suppressed
        session.suppressed = True
        try:
            yield
        finally:
            session.suppressed = False

    def iterate():
        assert session.suppressed
        yield from rows
        if iteration_error:
            raise RuntimeError("synthetic secret SQL issuer subject")

    def execute(statement, *, bind_arguments):
        assert bind_arguments == {"bind": session.get_bind.return_value}
        assert session.suppressed
        session.statements.append(statement)
        if execute_error:
            raise RuntimeError("synthetic secret SQL issuer subject")
        result = Mock()
        result.mappings.return_value = iterate()
        return result

    session.no_autoflush = suppress()
    session.execute.side_effect = execute
    return session


@pytest.mark.parametrize("role", ["owner", "manager", "staff"])
def test_context_roles_and_no_mutations(role):
    session = session_for([fact(role=role)])
    result = resolve_current_user(session, IDENTITY)
    assert result.model_dump() == {
        "user": {"id": 1, "name": " Alice ", "role": role},
        "restaurant": {"id": 2, "name": " Cafe ", "currency": "USD", "timezone": "UTC"},
    }
    assert len(session.statements) == 1
    assert not session.suppressed
    for method in ("flush", "commit", "rollback", "close", "add", "delete", "begin"):
        getattr(session, method).assert_not_called()


@pytest.mark.parametrize("rows", [[], [fact(state="disabled")], [fact(user_is_active=False)],
                                    [fact(role="admin")], [fact(role="Manager")], [fact(role="staff ")]])
def test_valid_denied_facts(rows):
    with pytest.raises(CurrentUserAccessDenied, match=r"^Access denied\.$"):
        resolve_current_user(session_for(rows), IDENTITY)


@pytest.mark.parametrize("changes", [
    {"user_id": None}, {"restaurant_id": None}, {"link_user_id": 3},
    {"user_restaurant_id": 3}, {"issuer": "other"}, {"subject": "other"},
    {"link_id": True}, {"lifecycle_version": 0}, {"lifecycle_version": "1"},
    {"state": "unknown"}, {"state": None}, {"user_is_active": 1},
    {"created_at": None}, {"created_at": STAMP.replace(tzinfo=None)},
    {"updated_at": STAMP.isoformat()}, {"user_name": " "}, {"user_name": 3},
    {"restaurant_name": None}, {"currency": "usd"}, {"timezone": "Unknown/Synthetic"},
    {"role": None}, {"role": ""}, {"role": "x" * 51}, {"user_id": 2147483648},
])
def test_corrupt_facts(changes):
    with pytest.raises(CurrentUserInconsistent, match=r"^Unable to resolve account context\.$"):
        resolve_current_user(session_for([fact(**changes)]), IDENTITY)


@pytest.mark.parametrize("rows", [[fact(), fact()], [{}], [fact(state="disabled", restaurant_id=None)]])
def test_duplicates_missing_and_corruption_before_denial(rows):
    with pytest.raises(CurrentUserInconsistent):
        resolve_current_user(session_for(rows), IDENTITY)


@pytest.mark.parametrize("identity", [
    None, {"issuer": IDENTITY.issuer, "subject": IDENTITY.subject},
    SimpleNamespace(issuer=IDENTITY.issuer, subject=IDENTITY.subject),
    VerifiedCognitoIdentity("", "sub"), VerifiedCognitoIdentity("x" * 513, "sub"),
    VerifiedCognitoIdentity("issuer", "x" * 129), VerifiedCognitoIdentity("issuer", "s ub"),
    VerifiedCognitoIdentity("issuer", "sub\x00"), VerifiedCognitoIdentity("issuer", True),
    VerifiedCognitoIdentity("issuer\n", "sub"),
])
def test_invalid_identity_never_executes(identity):
    session = session_for([fact()])
    with pytest.raises(CurrentUserInputError):
        resolve_current_user(session, identity)
    session.execute.assert_not_called()


def test_identity_subclass_rejected():
    class OtherIdentity(VerifiedCognitoIdentity):
        pass
    with pytest.raises(CurrentUserInputError):
        resolve_current_user(session_for([]), OtherIdentity(IDENTITY.issuer, IDENTITY.subject))


@pytest.mark.parametrize("state", ["transaction", "new", "dirty", "deleted"])
def test_nonfresh_session_rejected_before_execute(state):
    session = session_for([fact()])
    if state == "transaction":
        session.in_transaction.return_value = True
    else:
        setattr(session, state, {object()})
    with pytest.raises(CurrentUserSessionError):
        resolve_current_user(session, IDENTITY)
    session.execute.assert_not_called()


def test_unbound_real_session_with_pending_object_is_rejected_without_connection():
    session = Session()
    session.add(User(name="synthetic", email="synthetic@example.invalid", role="staff", restaurant_id=1))
    with pytest.raises(CurrentUserSessionError):
        resolve_current_user(session, IDENTITY)
    session.close()


@pytest.mark.parametrize("fault", ["execute_error", "iteration_error"])
def test_database_errors_sanitized_and_no_transaction_management(fault):
    session = session_for([fact()], **{fault: True})
    with pytest.raises(CurrentUserUnavailable) as caught:
        resolve_current_user(session, IDENTITY)
    assert str(caught.value) == "Authentication service unavailable."
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
    assert not session.suppressed
    for method in ("flush", "commit", "rollback", "close"):
        getattr(session, method).assert_not_called()


def test_one_scalar_exact_identity_outerjoin_no_limit_or_activity_filter():
    session = session_for([fact()])
    get_current_user_rows(session, IDENTITY.issuer, IDENTITY.subject)
    statement = session.statements[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert sql.count("SELECT") == 1 and sql.count("LEFT OUTER JOIN") == 2
    assert "LIMIT" not in sql
    assert "user_identity_links.issuer =" in sql and "user_identity_links.subject =" in sql
    assert "state" not in sql.split("WHERE")[1] and "is_active" not in sql.split("WHERE")[1]
    assert set(compiled.params.values()) == {IDENTITY.issuer, IDENTITY.subject}
    assert all(description["type"] is not User for description in statement.column_descriptions)
    assert not statement._propagate_attrs.get("compile_state_plugin")


def test_new_calls_read_changed_facts_without_cache():
    first = resolve_current_user(session_for([fact()]), IDENTITY)
    second = resolve_current_user(session_for([fact(role="staff", user_restaurant_id=9, restaurant_id=9)]), IDENTITY)
    assert first.user.role == "manager" and first.restaurant.id == 2
    assert second.user.role == "staff" and second.restaurant.id == 9
    with pytest.raises(CurrentUserAccessDenied):
        resolve_current_user(session_for([fact(state="disabled")]), IDENTITY)


def test_snapshot_has_no_invented_version_or_timestamp_order_rules():
    row = fact(lifecycle_version=1, updated_at=STAMP.replace(year=2025))
    assert resolve_current_user(session_for([row]), IDENTITY).user.id == 1


def test_exact_identity_bounds_and_opaque_case_preserved():
    identity = VerifiedCognitoIdentity("X" * 512, "Y" * 128)
    session = session_for([fact(issuer=identity.issuer, subject=identity.subject)])
    assert resolve_current_user(session, identity).user.id == 1
    assert set(session.statements[0].compile().params.values()) == {identity.issuer, identity.subject}


def test_real_fresh_engine_bound_session_uses_mocked_scalar_execute_only():
    session = Session(bind=Mock(spec=Engine))
    result = Mock()
    result.mappings.return_value = iter([fact()])
    session.execute = Mock(return_value=result)
    try:
        assert resolve_current_user(session, IDENTITY).user.id == 1
        session.execute.assert_called_once()
        assert not session.in_transaction()
    finally:
        session.close()


def test_non_session_rejected():
    with pytest.raises(CurrentUserSessionError):
        resolve_current_user(object(), IDENTITY)


@pytest.mark.parametrize("missing", list(fact()))
def test_missing_required_scalar_field_is_inconsistent(missing):
    row = fact()
    row.pop(missing)
    with pytest.raises(CurrentUserInconsistent):
        resolve_current_user(session_for([row]), IDENTITY)


def test_session_precondition_fault_is_sanitized_without_execute():
    session = session_for([fact()])
    session.in_transaction.side_effect = RuntimeError("synthetic private diagnostics")
    with pytest.raises(CurrentUserSessionError) as caught:
        resolve_current_user(session, IDENTITY)
    assert str(caught.value) == "A new dedicated session is required."
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
    session.execute.assert_not_called()


def test_malformed_row_error_is_sanitized():
    with pytest.raises(CurrentUserInconsistent) as caught:
        resolve_current_user(session_for([{ "issuer": "synthetic private diagnostics" }]), IDENTITY)
    assert str(caught.value) == "Unable to resolve account context."
    assert caught.value.__cause__ is None and caught.value.__suppress_context__


@pytest.mark.parametrize("transactional", [False, True])
def test_connection_bound_session_rejected_even_when_session_is_fresh(transactional):
    connection = Mock(spec=Connection)
    connection.in_transaction.return_value = transactional
    session = Session(bind=connection)
    session.execute = Mock()
    try:
        assert not session.in_transaction()
        with pytest.raises(CurrentUserSessionError):
            resolve_current_user(session, IDENTITY)
        session.execute.assert_not_called()
        connection.execute.assert_not_called()
        connection.begin.assert_not_called()
    finally:
        session.close()


def test_table_specific_connection_bind_is_also_rejected():
    from app.models.user_identity_link import UserIdentityLink
    connection = Mock(spec=Connection)
    session = Session(binds={UserIdentityLink.__table__: connection})
    session.execute = Mock()
    try:
        with pytest.raises(CurrentUserSessionError):
            resolve_current_user(session, IDENTITY)
        session.execute.assert_not_called()
        connection.execute.assert_not_called()
    finally:
        session.close()


@pytest.mark.parametrize("bind", [None, object()])
def test_unusable_binding_rejected_before_execution(bind):
    session = session_for([fact()])
    session.get_bind.return_value = bind
    with pytest.raises(CurrentUserSessionError):
        resolve_current_user(session, IDENTITY)
    session.execute.assert_not_called()


def test_effective_bind_fault_is_sanitized_before_execution():
    session = session_for([fact()])
    session.get_bind.side_effect = RuntimeError("synthetic private binding diagnostics")
    with pytest.raises(CurrentUserSessionError) as caught:
        resolve_current_user(session, IDENTITY)
    assert str(caught.value) == "A new dedicated session is required."
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
    session.execute.assert_not_called()
