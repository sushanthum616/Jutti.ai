"""Offline two-account pilot contract, not live enrollment or PostgreSQL proof.

Real RS256 verification and safe app admission are retained; only scalar account
facts and report service results are substituted. Connections are forbidden.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api import inventory_low_stock as low_api
from app.api import inventory_movement_history as history_api
from app.core.cognito_token_verifier import VerifiedCognitoIdentity, VerificationUnavailable
from app.main import create_app
from app.schemas.inventory_low_stock import InventoryLowStockRead
from app.services import current_user
from test_current_user_api import no_network_or_database
from test_current_user_api_postgres import (
    ISSUER, SyntheticRuntime, signed_access, signing_keys,
)
from test_current_user_service import fact
from test_inventory_movement_history_api import report as history_report

KINDS = ("me", "low_stock", "history")


def path(kind, restaurant_id):
    if kind == "me":
        return "/api/v1/auth/me"
    if kind == "low_stock":
        return f"/api/v1/restaurants/{restaurant_id}/inventory/low-stock"
    return f"/api/v1/restaurants/{restaurant_id}/ingredients/7/inventory/history"


@pytest.fixture
def pilot(monkeypatch, signing_keys):
    identities = {
        subject: VerifiedCognitoIdentity(ISSUER, subject)
        for subject in ("ManagerAlpha", "ManagerBeta")
    }
    rows = {
        subject: fact(issuer=ISSUER, subject=subject, link_id=number,
                      link_user_id=number, user_id=number,
                      user_restaurant_id=restaurant, restaurant_id=restaurant,
                      user_name=subject, restaurant_name=name)
        for number, (subject, restaurant, name) in enumerate((
            ("ManagerAlpha", 11, "Synthetic Alpha Kitchen"),
            ("ManagerBeta", 22, "Synthetic Beta Cafe")), 1)
    }
    state = SimpleNamespace(rows=rows, sessions=[], reports=[], context_reads=[],
                            barrier=None, store_failure=False, identities=identities)
    engine = create_engine("sqlite://")  # Construction only; fixture forbids connections.

    class OwnedSession(Session):
        def __init__(self):
            super().__init__(engine)
            self.rollbacks = self.closes = 0
            self.owner_thread = threading.get_ident()
            self.commit = Mock(side_effect=AssertionError("Read pilot must not commit"))
            self.flush = Mock(side_effect=AssertionError("Read pilot must not flush"))

        def rollback(self):
            assert self.owner_thread == threading.get_ident()
            self.rollbacks += 1
            return super().rollback()

        def close(self):
            assert self.owner_thread == threading.get_ident()
            self.closes += 1
            return super().close()

    def factory():
        session = OwnedSession()
        state.sessions.append(session)
        return session

    def read_context(session, issuer, subject):
        assert issuer == ISSUER and subject in rows
        assert not session.in_transaction() and not session.new
        assert not session.dirty and not session.deleted
        session.info["subject"] = subject
        state.context_reads.append((session, subject))
        if state.barrier is not None:
            state.barrier.wait(timeout=10)
        if state.store_failure:
            raise RuntimeError("private account store diagnostics")
        return [dict(rows[subject])]

    def record_report(session, kind, restaurant_id):
        assert session.info["subject"] in rows
        assert rows[session.info["subject"]]["restaurant_id"] == restaurant_id
        assert session.owner_thread == threading.get_ident()
        assert not session.in_transaction()
        state.reports.append((session, kind, restaurant_id))

    def low_stock(session, restaurant_id):
        record_report(session, "low_stock", restaurant_id)
        return InventoryLowStockRead(
            restaurant_id=restaurant_id,
            calculation_basis="saved_stock_and_configured_thresholds",
            ingredients=({
                "ingredient_id": 7, "name": f"Stock for {restaurant_id}",
                "unit": "grams", "is_active": True, "quantity_on_hand": None,
                "stock_updated_at": None, "threshold_quantity": None,
                "threshold_unit": None, "status": "unknown_stock",
            },),
        )

    def history(session, restaurant_id, ingredient_id, *, limit=50,
                before_movement_id=None):
        record_report(session, "history", restaurant_id)
        assert ingredient_id == 7 and before_movement_id is None
        assert session.rollbacks == 1  # Admission snapshot ended before history.
        result = history_report(restaurant_id, ingredient_id, limit)
        return result.model_copy(update={"name": f"History for {restaurant_id}"})

    monkeypatch.setattr(current_user, "get_current_user_rows", read_context)
    monkeypatch.setattr(low_api, "get_inventory_low_stock", low_stock)
    monkeypatch.setattr(history_api, "get_inventory_movement_history", history)
    state.runtime = SyntheticRuntime(ISSUER, signing_keys[0], [])
    state.tokens = {subject: signed_access(signing_keys[0], identity)
                    for subject, identity in identities.items()}
    state.expired = signed_access(signing_keys[0], identities["ManagerAlpha"], expired=True)
    state.app = create_app(auth_runtime=state.runtime, auth_session_factory=factory)
    with TestClient(state.app) as client:
        state.client = client
        yield state
    assert len({id(session) for session in state.sessions}) == len(state.sessions)
    for session in state.sessions:
        assert session.closes == 1 and session.rollbacks >= 1
        assert not session.in_transaction()
        assert not session.new and not session.dirty and not session.deleted
        assert not session.identity_map
        session.commit.assert_not_called()
        session.flush.assert_not_called()


def request(pilot, kind, restaurant_id, *, subject="ManagerAlpha", token=None):
    response = pilot.client.get(
        path(kind, restaurant_id),
        headers={"Authorization": "Bearer " + (token or pilot.tokens[subject])})
    assert response.headers["cache-control"] == "no-store"
    return response


def test_concurrent_managers_read_own_context_and_reports_without_cross_account_leak(pilot):
    before = deepcopy(pilot.rows)
    pilot.barrier = threading.Barrier(2)

    def manager(subject, restaurant_id):
        for kind in KINDS:
            response = request(pilot, kind, restaurant_id, subject=subject)
            assert response.status_code == 200
            body = response.json()
            if kind == "me":
                assert body["user"]["name"] == subject
                assert body["restaurant"]["id"] == restaurant_id
                assert body["restaurant"]["name"] == before[subject]["restaurant_name"]
            else:
                assert body["restaurant_id"] == restaurant_id
                expected = f"Stock for {restaurant_id}" if kind == "low_stock" else f"History for {restaurant_id}"
                assert (body["ingredients"][0]["name"] if kind == "low_stock" else body["name"]) == expected

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(manager, subject, restaurant)
                   for subject, restaurant in (("ManagerAlpha", 11), ("ManagerBeta", 22))]
        for future in futures:
            future.result(timeout=20)
    pilot.barrier = None
    assert len(pilot.sessions) == 6 and len(pilot.reports) == 4
    assert len({session.owner_thread for session in pilot.sessions}) >= 2
    for subject, foreign in (("ManagerAlpha", 22), ("ManagerBeta", 11)):
        for kind in ("low_stock", "history"):
            response = request(pilot, kind, foreign, subject=subject)
            assert response.status_code == 403
            assert response.json() == {"detail": "Access denied."}
    assert len(pilot.reports) == 4  # Neither foreign report seam was reached.
    assert len(pilot.context_reads) == len(pilot.sessions) == 10
    assert pilot.rows == before


def test_same_signed_token_rereads_changed_restaurant_for_both_reports(pilot):
    for kind in KINDS:
        assert request(pilot, kind, 11).status_code == 200
    pilot.rows["ManagerAlpha"].update(
        restaurant_id=22, user_restaurant_id=22, restaurant_name="Synthetic Beta Cafe")
    context = request(pilot, "me", 22)
    assert context.status_code == 200 and context.json()["restaurant"]["id"] == 22
    for kind in ("low_stock", "history"):
        assert request(pilot, kind, 11).status_code == 403
        assert request(pilot, kind, 22).status_code == 200
    assert [restaurant for _, _, restaurant in pilot.reports] == [11, 11, 22, 22]
    assert len(pilot.sessions) == 8


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("changes", [
    {"state": "disabled"}, {"user_is_active": False}, {"role": "staff"},
])
def test_followup_eligibility_change_is_fresh_and_does_not_affect_other_manager(pilot, kind, changes):
    assert request(pilot, kind, 11).status_code == 200
    calls = len(pilot.reports)
    pilot.rows["ManagerAlpha"].update(changes)
    response = request(pilot, kind, 11)
    expected = 200 if kind == "me" and changes == {"role": "staff"} else 403
    assert response.status_code == expected
    if expected == 403:
        assert response.json() == {"detail": "Access denied."}
    assert len(pilot.reports) == calls
    assert request(pilot, kind, 22, subject="ManagerBeta").status_code == 200
    assert len(pilot.sessions) == 3


@pytest.mark.parametrize("kind", KINDS)
def test_expired_signed_credentials_never_open_session_or_report(pilot, kind):
    response = request(pilot, kind, 11, token=pilot.expired)
    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required."}
    assert response.headers["www-authenticate"] == "Bearer"
    assert not pilot.sessions and not pilot.context_reads and not pilot.reports


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("outage", ["provider", "store"])
def test_outage_fails_closed_then_same_app_recovers_without_leaking_diagnostics(
        pilot, monkeypatch, kind, outage, caplog):
    lookup = pilot.runtime.public_key
    if outage == "provider":
        monkeypatch.setattr(pilot.runtime, "public_key",
                            Mock(side_effect=VerificationUnavailable()))
    else:
        pilot.store_failure = True
    response = request(pilot, kind, 11)
    assert response.status_code == 503
    assert response.json() == {"detail": "Authentication service unavailable."}
    assert not pilot.reports
    assert len(pilot.sessions) == (0 if outage == "provider" else 1)
    if pilot.sessions:
        assert pilot.sessions[0].closes == pilot.sessions[0].rollbacks == 1
    assert "private" not in response.text + caplog.text
    monkeypatch.setattr(pilot.runtime, "public_key", lookup)
    pilot.store_failure = False
    assert request(pilot, kind, 22, subject="ManagerBeta").status_code == 200
