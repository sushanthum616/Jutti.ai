"""Saved-sales HTTP admission and response checks with synthetic account facts.

Database and network connections are forbidden. The concurrent account test keeps
real RS256 credential verification while substituting report results only.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date
from decimal import Decimal
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api import saved_sales as api
from app.api.dependencies import get_db
from app.core.cognito_token_verifier import InvalidCredential, VerificationUnavailable
from app.core.config import CorsSettings
from app.main import create_app, create_legacy_development_app
from app.schemas.saved_sales import SavedSalesSummaryRead
from app.services import current_user
from app.services.saved_sales import SavedSalesError
from test_current_user_api import HEADERS, no_network_or_database, setup as context_setup
from test_current_user_api_postgres import ISSUER, SyntheticRuntime, signed_access, signing_keys
from test_current_user_service import fact

PATH = "/api/v1/restaurants/1/sales/saved-summary"
ORIGIN = "http://127.0.0.1:5173"
DATES = {"start_date": "2026-01-01", "end_date": "2026-01-31"}
_UNSET = object()


def report(restaurant_id=1, *, start_date="2026-01-01", end_date="2026-01-31", **changes):
    values = dict(restaurant_id=restaurant_id, currency="USD", timezone="UTC",
                  start_date=start_date, end_date=end_date,
                  completed_order_count=2, sales_revenue=Decimal("27.10"))
    return SavedSalesSummaryRead(**dict(values, **changes))


@pytest.fixture
def http(context_setup, monkeypatch):
    state = context_setup
    state.rows[0].update(user_restaurant_id=1, restaurant_id=1)
    state.calls, state.failure, state.result = [], None, _UNSET
    app = create_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]),
                     auth_runtime=state.runtime, auth_session_factory=state.factory)

    def read(session, restaurant_id, period):
        assert session is state.sessions[-1]
        session.rollback.assert_called_once_with()  # Admission transaction ended.
        assert not session.in_transaction()
        state.calls.append((restaurant_id, period.start_date, period.end_date))
        if state.failure is not None:
            raise state.failure
        return (state.result if state.result is not _UNSET else
                report(restaurant_id, start_date=period.start_date, end_date=period.end_date))

    app.dependency_overrides[get_db] = Mock(side_effect=AssertionError("Legacy store forbidden"))
    monkeypatch.setattr(api, "get_saved_sales_summary", read)
    with TestClient(app, headers=HEADERS) as client:
        yield client, state
    for session in state.sessions:
        assert session.rollback.call_count >= 1
        session.close.assert_called_once_with()
        session.commit.assert_not_called()
        session.flush.assert_not_called()
    app.dependency_overrides[get_db].assert_not_called()


def assert_error(response, status, detail=None):
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    if detail is not None:
        assert response.json() == {"detail": detail}
    if status == 401:
        assert response.headers["www-authenticate"] == "Bearer"


def test_exact_customer_contract_preserves_money_and_unknown_source_coverage(http):
    client, state = http
    response = client.get(PATH, params=DATES, headers={"Origin": ORIGIN})
    assert response.status_code == 200
    assert response.json() == {
        "restaurant_id": 1, "currency": "USD", "timezone": "UTC",
        "start_date": "2026-01-01", "end_date": "2026-01-31",
        "completed_order_count": 2, "sales_revenue": "27.10",
        "calculation_basis": "saved_completed_order_items", "source_coverage": "not_established",
    }
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers
    assert state.calls == [(1, date(2026, 1, 1), date(2026, 1, 31))]
    assert state.sessions[0].rollback.call_count == 2


def test_no_saved_sales_is_zero_with_coverage_still_unknown(http):
    client, state = http
    state.result = report(completed_order_count=0, sales_revenue=Decimal("0"))
    response = client.get(PATH, params=DATES)
    assert response.status_code == 200
    assert response.json()["sales_revenue"] == "0.00"
    assert response.json()["completed_order_count"] == 0
    assert response.json()["source_coverage"] == "not_established"


@pytest.mark.parametrize("role", ["owner", "manager"])
def test_each_eligible_role_may_read_an_explicit_period(http, role):
    client, state = http
    state.rows[0]["role"] = role
    response = client.get(PATH, params={"start_date": "2026-03-08", "end_date": "2026-03-08"})
    assert response.status_code == 200
    assert state.calls == [(1, date(2026, 3, 8), date(2026, 3, 8))]


@pytest.mark.parametrize("value", ["0", "-1", "2147483648", "abc", "1.5"])
def test_invalid_restaurant_never_reads_summary(http, value):
    client, state = http
    assert_error(client.get(PATH.replace("/1/", f"/{value}/"), params=DATES), 422)
    assert not state.calls


@pytest.mark.parametrize("params", [
    {}, {"start_date": "2026-01-01"}, {"end_date": "2026-01-31"},
    {"start_date": "", "end_date": "2026-01-31"},
    {"start_date": "2026-1-01", "end_date": "2026-01-31"},
    {"start_date": "2026-02-30", "end_date": "2026-03-01"},
    {"start_date": "1767225600", "end_date": "2026-01-31"},
    {"start_date": "2026-01-01T00:00:00Z", "end_date": "2026-01-31"},
    {"start_date": "2026-01-02", "end_date": "2026-01-01"},
    {"start_date": "2026-01-01", "end_date": "2026-02-01"},
    dict(DATES, restaurant_id="3"), dict(DATES, actor_id="1"), dict(DATES, timezone="UTC"),
    dict(DATES, status="completed"), dict(DATES, limit="100"),
    [("start_date", "2026-01-01"), ("start_date", "2026-01-01"), ("end_date", "2026-01-31")],
    [("start_date", "2026-01-01"), ("end_date", "2026-01-31"), ("end_date", "2026-01-31")],
    [("start_date", "2026-01-01"), ("end_date", "2026-01-31"), ("", "")],
])
def test_invalid_missing_duplicate_or_unsupported_dates_never_read_summary(http, params):
    client, state = http
    response = client.get(PATH, params=params)
    assert_error(response, 422, "Unsupported saved-sales request input.")
    assert not state.calls
    assert state.sessions[0].rollback.call_count == 1


@pytest.mark.parametrize("credential", ["", "Basic invalid", "Bearer  invalid"])
def test_malformed_credential_precedes_path_and_reporting_input(http, credential):
    client, state = http
    response = client.get(PATH.replace("/1/", "/invalid/") + "?unknown=private",
                          headers={"Authorization": credential})
    assert_error(response, 401, "Authentication required.")
    assert not state.calls and not state.events


@pytest.mark.parametrize("failure,status", [(InvalidCredential(), 401),
                                           (VerificationUnavailable(), 503)])
def test_provider_denials_never_open_store(http, failure, status):
    client, state = http
    state.runtime.verify.side_effect = failure
    assert_error(client.get(PATH, params=DATES), status)
    assert not state.sessions and not state.calls


@pytest.mark.parametrize("changes,foreign", [
    ({"role": "staff"}, False), ({"user_is_active": False}, False),
    ({"state": "disabled"}, False), ({}, True),
])
def test_role_link_and_scope_denials_precede_reporting_input(http, changes, foreign):
    client, state = http
    state.rows[0].update(changes)
    path = PATH.replace("/1/", "/3/") if foreign else PATH
    assert_error(client.get(path + "?start_date=private&unknown=private"), 403, "Access denied.")
    assert not state.calls
    assert state.sessions[0].rollback.call_count == 1


@pytest.mark.parametrize("changes", [
    {"role": "staff"}, {"state": "disabled"}, {"user_is_active": False},
    {"user_restaurant_id": 3, "restaurant_id": 3},
])
def test_followup_summary_rechecks_account_and_restaurant(http, changes):
    client, state = http
    assert client.get(PATH, params=DATES).status_code == 200
    state.rows[0].update(changes)
    assert_error(client.get(PATH, params=DATES), 403, "Access denied.")
    assert len(state.calls) == 1 and len(state.sessions) == 2
    assert state.sessions[0] is not state.sessions[1]


class _SqlFailure(Exception):
    def __init__(self, sqlstate):
        self.sqlstate = sqlstate
        super().__init__("private-driver-diagnostics")


@pytest.mark.parametrize("failure,status,detail", [
    (RuntimeError("private-summary-diagnostics"), 500, "Unable to read saved sales summary."),
    (SavedSalesError("invalid_period"), 422, "Unsupported saved-sales request input."),
    (SavedSalesError("capacity_exceeded"), 503, "Saved sales summary unavailable."),
    (SavedSalesError("private-inconsistency"), 500, "Unable to read saved sales summary."),
    (OperationalError("private-SQL", {}, _SqlFailure("57014")), 503, "Saved sales summary unavailable."),
    (OperationalError("private-SQL", {}, _SqlFailure("55P03")), 503, "Saved sales summary unavailable."),
    (OperationalError("private-SQL", {}, _SqlFailure("XX000")), 500, "Unable to read saved sales summary."),
])
def test_sanitized_failure_and_recovery_in_fresh_request(http, caplog, failure, status, detail):
    client, state = http
    state.failure = failure
    response = client.get(PATH, params=DATES, headers={"Origin": ORIGIN})
    assert_error(response, status, detail)
    assert "private-" not in response.text + caplog.text
    assert all(not record.exc_info for record in caplog.records)
    assert response.headers["access-control-allow-origin"] == ORIGIN
    state.failure = None
    assert client.get(PATH, params=DATES).status_code == 200
    assert len(state.calls) == len(state.sessions) == 2


@pytest.mark.parametrize("changes", [
    {"restaurant_id": 3}, {"start_date": date(2026, 1, 2)}, {"end_date": date(2026, 1, 30)},
    {"completed_order_count": True}, {"sales_revenue": Decimal("0.001")},
    {"currency": "private-invalid"}, {"timezone": "private-invalid"},
    {"calculation_basis": "toast"}, {"source_coverage": "complete"},
])
def test_constructed_inconsistent_service_output_fails_closed(http, changes):
    client, state = http
    values = report().model_dump()
    values.update(changes)
    state.result = SavedSalesSummaryRead.model_construct(**values)
    response = client.get(PATH, params=DATES)
    assert_error(response, 500, "Unable to read saved sales summary.")
    assert "private-" not in response.text


def test_missing_service_result_is_an_error_not_zero(http):
    client, state = http
    state.result = None
    assert_error(client.get(PATH, params=DATES), 500, "Unable to read saved sales summary.")


@pytest.mark.parametrize("content", ['{"restaurant_id":3,"start_date":"2020-01-01"}', '{"broken":'])
def test_get_body_cannot_override_scope_or_dates(http, content):
    client, state = http
    response = client.request("GET", PATH, params=DATES, content=content,
                              headers={"Content-Type": "application/json"})
    assert response.status_code == 200
    assert state.calls == [(1, date(2026, 1, 1), date(2026, 1, 31))]


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_write_methods_do_not_open_context_or_store(http, method):
    client, state = http
    assert client.request(method, PATH, params=DATES).status_code == 405
    assert not state.events and not state.calls


def test_missing_runtime_fails_closed():
    with TestClient(create_app()) as client:
        assert_error(client.get(PATH, params=DATES), 401, "Authentication required.")
        assert_error(client.get(PATH, params=DATES, headers=HEADERS), 503,
                     "Saved sales summary unavailable.")


def test_failed_admission_rollback_never_enters_reporting_snapshot(http, monkeypatch):
    client, state = http
    read_context = current_user.get_current_user_rows

    def fail_after_context(session, issuer, subject):
        rows = read_context(session, issuer, subject)
        session.rollback.side_effect = RuntimeError("private-rollback-diagnostics")
        return rows

    monkeypatch.setattr(current_user, "get_current_user_rows", fail_after_context)
    response = client.get(PATH, params=DATES)
    assert_error(response, 503, "Saved sales summary unavailable.")
    assert not state.calls
    assert "private-" not in response.text
    assert state.sessions[0].rollback.call_count == 2


def test_maximum_restaurant_id_is_admitted_without_coercing_foreign_scope(http):
    client, state = http
    state.rows[0].update(user_restaurant_id=2147483647, restaurant_id=2147483647)
    response = client.get(PATH.replace("/1/", "/2147483647/"), params=DATES)
    assert response.status_code == 200
    assert state.calls == [(2147483647, date(2026, 1, 1), date(2026, 1, 31))]


@pytest.mark.parametrize("enabled", [False, True])
def test_bearer_preflight_is_independent_exact_path_and_get_only(enabled):
    settings = CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN],
                            cors_saved_sales_enabled=enabled)
    headers = {"Origin": ORIGIN, "Access-Control-Request-Method": "GET",
               "Access-Control-Request-Headers": "Authorization"}
    with TestClient(create_app(settings)) as client:
        response = client.options(PATH, headers=headers)
        assert response.status_code == (200 if enabled else 400)
        for path in (PATH + "/", PATH.replace("/1/", "/2147483648/"),
                     "/api/v1/restaurants/1/dashboard/summary", "/api/v1/auth/me",
                     "/api/v1/restaurants/1/orders/saved", "/api/v1/restaurants/1/inventory/low-stock"):
            assert client.options(path, headers=headers).status_code == 400
        assert client.options(PATH, headers=dict(headers, **{
            "Access-Control-Request-Method": "POST"})).status_code == 400
        assert client.options(PATH, headers=dict(headers, Origin="https://untrusted.example")).status_code == 400
        assert "access-control-allow-credentials" not in response.headers


def test_openapi_exposes_only_saved_summary_contract_and_preserves_legacy_isolation(http):
    client, state = http
    document = client.app.openapi()
    operation = document["paths"]["/api/v1/restaurants/{restaurant_id}/sales/saved-summary"]
    assert set(operation) == {"get"}
    assert "requestBody" not in operation["get"]
    assert {"200", "401", "403", "422", "500", "503"} <= set(operation["get"]["responses"])
    assert {(p["in"], p["name"]) for p in operation["get"]["parameters"]} == {
        ("path", "restaurant_id"), ("query", "start_date"), ("query", "end_date"),
    }
    legacy_path = "/api/v1/restaurants/{restaurant_id}/dashboard/summary"
    assert legacy_path not in document["paths"]
    assert client.get("/api/v1/restaurants/1/dashboard/summary", params=DATES).status_code == 404
    legacy = create_legacy_development_app(CorsSettings(_env_file=None))
    assert legacy_path in legacy.openapi()["paths"]
    assert not state.calls and not state.events


def test_concurrent_signed_managers_never_share_summary_context(monkeypatch, signing_keys):
    rows = {
        subject: fact(issuer=ISSUER, subject=subject, link_id=identifier,
                      link_user_id=identifier, user_id=identifier,
                      user_restaurant_id=restaurant, restaurant_id=restaurant)
        for subject, identifier, restaurant in (("Alpha", 1, 11), ("Beta", 2, 22))
    }
    before = deepcopy(rows)
    identities = {subject: SimpleNamespace(issuer=ISSUER, subject=subject) for subject in rows}
    runtime = SyntheticRuntime(ISSUER, signing_keys[0], [])
    tokens = {subject: signed_access(signing_keys[0], identity)
              for subject, identity in identities.items()}
    engine = create_engine("sqlite://")  # Construction only; connection guard remains active.
    barrier, sessions, reads = threading.Barrier(2), [], []

    def factory():
        session = Session(engine)
        session.info["owner_thread"] = threading.get_ident()
        session.commit = Mock(side_effect=AssertionError("read must not commit"))
        session.flush = Mock(side_effect=AssertionError("read must not flush"))
        session.rollback = Mock()
        session.close = Mock()
        sessions.append(session)
        return session

    def context(session, issuer, subject):
        assert issuer == ISSUER and subject in rows
        session.info["subject"] = subject
        barrier.wait(timeout=10)
        return [dict(rows[subject])]

    def read(session, restaurant_id, period):
        subject = session.info["subject"]
        assert rows[subject]["restaurant_id"] == restaurant_id
        assert session.info["owner_thread"] == threading.get_ident()
        session.rollback.assert_called_once_with()
        reads.append((subject, restaurant_id))
        return report(restaurant_id, start_date=period.start_date, end_date=period.end_date,
                      sales_revenue=Decimal(restaurant_id))

    monkeypatch.setattr(current_user, "get_current_user_rows", context)
    monkeypatch.setattr(api, "get_saved_sales_summary", read)
    application = create_app(auth_runtime=runtime, auth_session_factory=factory)
    with TestClient(application) as client:
        def manager(subject, own, foreign):
            headers = {"Authorization": "Bearer " + tokens[subject]}
            own_response = client.get(PATH.replace("/1/", f"/{own}/"), params=DATES, headers=headers)
            assert own_response.status_code == 200
            assert own_response.json()["restaurant_id"] == own
            assert own_response.json()["sales_revenue"] == f"{own}.00"
            foreign_response = client.get(PATH.replace("/1/", f"/{foreign}/"), params=DATES, headers=headers)
            assert_error(foreign_response, 403, "Access denied.")

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(manager, subject, own, foreign)
                       for subject, own, foreign in (("Alpha", 11, 22), ("Beta", 22, 11))]
            for future in futures:
                future.result(timeout=20)
    assert sorted(reads) == [("Alpha", 11), ("Beta", 22)]
    assert rows == before and len(sessions) == 4
    assert len({id(session) for session in sessions}) == 4
    for session in sessions:
        assert session.rollback.call_count in {1, 2}
        session.close.assert_called_once_with()
        session.commit.assert_not_called()
        session.flush.assert_not_called()
