"""Database-free cancellation input, lock, transaction and failure checks."""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError

from app.repositories import order_cancellation as repository
from app.schemas.order_cancellation import OrderCancellationRequest
from app.services import order_cancellation as service


NOW = datetime(2026, 10, 4, tzinfo=timezone.utc)


def request(**changes):
    return OrderCancellationRequest.model_validate({
        "order_id": 3, "idempotency_key": uuid4(), "reason": " Customer changed plans ",
        **changes,
    })


def order(**changes):
    return dict(id=3, restaurant_id=1, status="open", created_at=NOW,
                completed_at=None, recorded_by_user_id=2, **changes) if not changes else {
        **order(), **changes,
    }


def evidence(req, **changes):
    return {
        "id": 9, "restaurant_id": 1, "order_id": req.order_id,
        "cancelled_by_user_id": 2, "cancellation_reason": req.reason,
        "cancelled_at": NOW, "idempotency_key": req.idempotency_key,
        "request_fingerprint": service.cancellation_request_fingerprint(1, 2, req),
        **changes,
    }


class SessionStub:
    def __init__(self):
        self.bind = Mock(spec=Engine)
        self.bind.dialect = SimpleNamespace(name="postgresql")
        self.new, self.dirty, self.deleted = (), (), ()
        self.outer = False
        self.committed = self.rolled_back = False
        self.connection_calls = 0
        self.autocommit = False
        self.isolation = "READ COMMITTED"

    def in_transaction(self):
        return self.outer

    def get_bind(self):
        return self.bind

    @contextmanager
    def begin(self):
        try:
            yield
        except BaseException:
            self.rolled_back = True
            raise
        else:
            self.committed = True

    def connection(self):
        self.connection_calls += 1
        return SimpleNamespace(
            connection=SimpleNamespace(driver_connection=SimpleNamespace(autocommit=self.autocommit)),
            get_isolation_level=lambda: self.isolation,
        )


@pytest.fixture
def execution(monkeypatch):
    session = SessionStub()
    hooks = {}
    defaults = {
        "lock_cancellation_actor": {"restaurant_id": 1, "is_active": True, "role": "manager"},
        "get_cancellation_order": order(), "get_cancellation_items": [],
        "get_order_cancellations": [], "order_has_stock_history": False,
        "get_existing_cancellation": None, "mark_order_cancelled": 1,
    }
    for name, value in defaults.items():
        hooks[name] = Mock(return_value=value)
        monkeypatch.setattr(service, name, hooks[name])
    hooks["claim_cancellation"] = Mock(side_effect=lambda session, **values: {
        "id": 9, "cancelled_at": NOW, **values,
    })
    monkeypatch.setattr(service, "claim_cancellation", hooks["claim_cancellation"])
    hooks["lock_cancellation_menu"] = Mock()
    monkeypatch.setattr(service, "lock_cancellation_menu", hooks["lock_cancellation_menu"])
    return session, hooks


def assert_code(code, session, req):
    with pytest.raises(service.OrderCancellationError) as caught:
        service.record_order_cancellation(session, 1, 2, req)
    assert caught.value.code == code
    assert str(caught.value) == code
    return caught.value


def test_fingerprint_canonical_context_and_exact_reason():
    req = request(reason=" café ")
    payload = dict(version=1, kind="order_cancellation", restaurant_id=1,
                   cancelled_by_user_id=2, order_id=3, reason=" café ")
    expected = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                        ensure_ascii=False).encode()).hexdigest()
    assert service.cancellation_request_fingerprint(1, 2, req) == expected
    assert service.cancellation_request_fingerprint(1, 2, request(reason=req.reason)) == expected
    for restaurant, actor, changed in [(2, 2, req), (1, 3, req),
                                       (1, 2, request(order_id=4, reason=req.reason)),
                                       (1, 2, request(reason=req.reason.strip()))]:
        assert service.cancellation_request_fingerprint(restaurant, actor, changed) != expected


@pytest.mark.parametrize("bad", [True, 0, -1, 2147483648, "1", 1.0])
def test_fingerprint_rejects_invalid_trusted_identifiers(bad):
    with pytest.raises(ValidationError):
        service.cancellation_request_fingerprint(bad, 2, request())
    with pytest.raises(ValidationError):
        service.cancellation_request_fingerprint(1, bad, request())


def test_constructed_request_cannot_bypass_validation(execution):
    session, hooks = execution
    req = OrderCancellationRequest.model_construct(order_id=True, idempotency_key=uuid4(), reason=" ")
    with pytest.raises(ValidationError):
        service.record_order_cancellation(session, 1, 2, req)
    assert session.connection_calls == 0
    hooks["lock_cancellation_actor"].assert_not_called()


@pytest.mark.parametrize("field", ["outer", "new", "dirty", "deleted"])
def test_fresh_session_guard_never_queries_or_commits(execution, field):
    session, hooks = execution
    setattr(session, field, True)
    assert_code("fresh_session_required", session, request())
    assert not session.committed and session.connection_calls == 0
    hooks["lock_cancellation_actor"].assert_not_called()


@pytest.mark.parametrize("boundary", ["connection", "dialect", "autocommit", "isolation"])
def test_transaction_boundaries(execution, boundary):
    session, hooks = execution
    code = "read_committed_transaction_required"
    if boundary == "connection":
        session.bind = object()
        code = "engine_bound_session_required"
    elif boundary == "dialect":
        session.bind.dialect.name = "sqlite"
        code = "postgresql_required"
    elif boundary == "autocommit":
        session.autocommit = True
    else:
        session.isolation = "SERIALIZABLE"
    assert_code(code, session, request())
    hooks["lock_cancellation_actor"].assert_not_called()
    assert not session.committed
    assert session.rolled_back == (boundary in {"autocommit", "isolation"})


def test_empty_order_cancels_and_returns_after_commit(execution):
    session, hooks = execution
    req = request()
    result = service.record_order_cancellation(session, 1, 2, req)
    assert session.committed and result.cancellation_reason == req.reason
    assert result.cancelled_at == NOW and result.cancellation_id == 9
    hooks["get_cancellation_order"].assert_called_once_with(session, 3, lock=True)
    hooks["mark_order_cancelled"].assert_called_once_with(session, 3)
    hooks["lock_cancellation_menu"].assert_not_called()


def test_matching_replay_never_writes(execution):
    session, hooks = execution
    req = request()
    row = evidence(req)
    hooks["get_cancellation_order"].return_value = order(status="cancelled")
    hooks["get_order_cancellations"].return_value = [row]
    hooks["get_existing_cancellation"].return_value = row
    result = service.record_order_cancellation(session, 1, 2, req)
    assert result == service._saved_evidence(row)[0]
    assert session.committed
    hooks["claim_cancellation"].assert_not_called()
    hooks["mark_order_cancelled"].assert_not_called()


@pytest.mark.parametrize("changed", [{"cancelled_at": None}, {"cancelled_at": NOW.replace(tzinfo=None)},
                                     {"request_fingerprint": "0" * 64}, {"id": True},
                                     {"cancellation_reason": " "}, {"idempotency_key": 42}])
def test_corrupt_own_evidence_rejected_before_incoming_comparison(execution, changed):
    session, hooks = execution
    req = request()
    hooks["get_cancellation_order"].return_value = order(status="cancelled")
    hooks["get_order_cancellations"].return_value = [evidence(req, **changed)]
    assert_code("order_state_inconsistent", session, req)
    hooks["get_existing_cancellation"].assert_not_called()
    assert session.rolled_back


@pytest.mark.parametrize("changes", [{"reason": "changed"}, {"order_id": 4}])
def test_valid_other_canonical_evidence_is_conflict(execution, changes):
    session, hooks = execution
    req = request()
    other = request(idempotency_key=req.idempotency_key, **changes)
    hooks["get_existing_cancellation"].return_value = evidence(other)
    assert_code("idempotency_conflict", session, req)
    hooks["claim_cancellation"].assert_not_called()
    hooks["get_cancellation_order"].assert_called_once_with(session, 3, lock=True)


@pytest.mark.parametrize("status", ["completed", "cancelled"])
def test_known_key_conflict_precedes_valid_terminal_state(execution, status):
    session, hooks = execution
    req = request()
    hooks["get_cancellation_order"].return_value = order(status=status)
    hooks["get_existing_cancellation"].return_value = evidence(request(
        idempotency_key=req.idempotency_key, order_id=4,
    ))
    assert_code("idempotency_conflict", session, req)


@pytest.mark.parametrize("status,code", [("completed", "already_completed"), ("cancelled", "already_cancelled")])
def test_legacy_terminal_states_do_not_backfill(execution, status, code):
    session, hooks = execution
    hooks["get_cancellation_order"].return_value = order(status=status)
    assert_code(code, session, request())
    hooks["claim_cancellation"].assert_not_called()


@pytest.mark.parametrize("change", ["timestamp", "stock", "duplicate", "foreign"])
def test_current_corruption_precedes_key_conflict(execution, change):
    session, hooks = execution
    req = request()
    if change == "timestamp":
        hooks["get_cancellation_order"].return_value = order(completed_at=NOW)
    elif change == "stock":
        hooks["order_has_stock_history"].return_value = True
    elif change == "duplicate":
        hooks["get_order_cancellations"].return_value = [evidence(req), evidence(req)]
    else:
        hooks["get_cancellation_items"].return_value = [dict(id=1, restaurant_id=2, order_id=3,
            menu_item_id=4, quantity=1, sale_price=Decimal("1.00"))]
    assert_code("order_state_inconsistent", session, req)
    hooks["get_existing_cancellation"].assert_not_called()


def test_inactive_menus_allowed_and_locked_in_sorted_order(execution):
    session, hooks = execution
    hooks["get_cancellation_items"].return_value = [dict(id=i, restaurant_id=1, order_id=3,
        menu_item_id=m, quantity=1, sale_price=Decimal("2.00")) for i, m in [(1, 8), (2, 4)]]
    hooks["lock_cancellation_menu"].side_effect = lambda session, menu_id: dict(
        id=menu_id, restaurant_id=1, name="Saved", category="", price=Decimal("3.00"), is_active=False,
    )
    service.record_order_cancellation(session, 1, 2, request())
    assert [call.args[1] for call in hooks["lock_cancellation_menu"].call_args_list] == [4, 8]


def test_conditional_update_failure_rolls_back(execution):
    session, hooks = execution
    hooks["mark_order_cancelled"].return_value = 0
    assert_code("order_state_inconsistent", session, request())
    assert session.rolled_back and not session.committed


def test_lost_claim_rereads_winner_in_separate_statement(execution):
    session, hooks = execution
    req = request()
    hooks["claim_cancellation"].side_effect = None
    hooks["claim_cancellation"].return_value = None
    hooks["get_existing_cancellation"].side_effect = [None, evidence(request(
        idempotency_key=req.idempotency_key, order_id=4,
    ))]
    assert_code("idempotency_conflict", session, req)
    assert hooks["get_existing_cancellation"].call_count == 2
    hooks["mark_order_cancelled"].assert_not_called()
    assert session.rolled_back


@pytest.mark.parametrize("sqlstate,code", [("40P01", "transaction_retry_required"),
    ("40001", "transaction_retry_required"), ("55P03", "transaction_retry_required"),
    ("23505", "database_error"), (None, "database_error")])
def test_dbapi_errors_are_safe_after_rollback(execution, sqlstate, code):
    session, hooks = execution
    original = Exception("postgresql://secret:password@host")
    original.sqlstate = sqlstate
    hooks["mark_order_cancelled"].side_effect = DBAPIError("secret SQL", {}, original)
    error = assert_code(code, session, request())
    assert session.rolled_back and not session.committed
    assert "secret" not in str(error) and error.__cause__ is None


class SQLCapture:
    def __init__(self):
        self.statements = []

    def execute(self, statement):
        self.statements.append(statement)
        return self

    def mappings(self):
        return self

    def one_or_none(self):
        return None

    def scalar(self, statement):
        self.statements.append(statement)
        return None

    def __iter__(self):
        return iter(())


def sql(capture):
    return str(capture.statements[-1].compile(dialect=postgresql.dialect()))


def test_sql_locks_and_unfiltered_history_contract():
    session = SQLCapture()
    repository.get_cancellation_order(session, 3, lock=True)
    assert "FOR NO KEY UPDATE" in sql(session)
    repository.lock_cancellation_actor(session, 2)
    assert "FOR SHARE" in sql(session)
    repository.lock_cancellation_menu(session, 4)
    assert "FOR SHARE" in sql(session)
    repository.order_has_stock_history(session, 3)
    history = sql(session)
    assert "FOR " not in history
    assert "restaurant_id" not in history and "kind" not in history
    repository.get_order_cancellations(session, 3)
    assert "restaurant_id =" not in sql(session)
    repository.get_existing_cancellation(session, 1, uuid4())
    assert "FOR " not in sql(session) and "JOIN" not in sql(session)
    repository.claim_cancellation(session, restaurant_id=1, order_id=3,
                                 cancelled_by_user_id=2, cancellation_reason="reason",
                                 idempotency_key=uuid4(), request_fingerprint="a" * 64)
    assert "ON CONFLICT DO NOTHING" in sql(session)
    assert "ON CONFLICT (" not in sql(session)
