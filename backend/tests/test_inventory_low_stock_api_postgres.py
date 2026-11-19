"""Real low-stock HTTP reads against a guarded, migrated owned scratch database.

Reuse the low-stock reader fixture's target/peer/revision/empty-state guards.
Synthetic signed credentials resolve real fixture User/link records; the same
owned Session then reads report facts. No development data/provider is accessed.
All identity setup and deliberate eligibility changes belong to this scratch DB.
"""
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, insert, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import CorsSettings
from app.main import create_app, create_legacy_development_app
from app.models import Ingredient, Inventory, User, UserIdentityLink
from test_inventory_low_stock_postgres import SAVED_AT, db, snapshot
from test_current_user_api_postgres import SyntheticRuntime, signed_access, signing_keys
from test_current_user_postgres import ISSUER
from app.core.cognito_token_verifier import VerifiedCognitoIdentity

ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture
def http(db, monkeypatch, signing_keys):
    from app.core import database

    session_events, runtime_events = [], []
    users, links, identities = {}, {}, {}
    # The imported fixture has verified an empty migrated scratch destination.
    # Its existing cleanup owns these synthetic rows as well as report facts.
    with db.engine.begin() as connection:
        for label, restaurant_id, role, active, state in [
            ("manager", db.restaurant_id, "manager", True, "active"),
            ("owner", db.restaurant_id, "owner", True, "active"),
            ("other", db.other_id, "owner", True, "active"),
            ("empty", db.empty_id, "manager", True, "active"),
            ("staff", db.restaurant_id, "staff", True, "active"),
            ("disabled", db.restaurant_id, "manager", True, "disabled"),
            ("inactive", db.restaurant_id, "manager", False, "active"),
        ]:
            user_id = connection.scalar(insert(User).values(
                restaurant_id=restaurant_id, name=f"Synthetic low-stock {label}",
                email=f"synthetic-low-stock-{label}@example.test", role=role,
                is_active=active).returning(User.id))
            subject = f"SyntheticLowStock-{label}"
            links[label] = connection.scalar(insert(UserIdentityLink).values(
                user_id=user_id, issuer=ISSUER, subject=subject, state=state,
            ).returning(UserIdentityLink.id))
            users[label] = user_id
            identities[label] = VerifiedCognitoIdentity(ISSUER, subject)

    class RequestSession(Session):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            session_events.append(("open", self))

        def rollback(self):
            try:
                return super().rollback()
            finally:
                session_events.append(("rollback", self))

        def close(self):
            try:
                return super().close()
            finally:
                session_events.append(("close", self))

    factory = sessionmaker(bind=db.engine, class_=RequestSession, autoflush=True)
    monkeypatch.setattr(database, "SessionLocal", factory)
    runtime = SyntheticRuntime(ISSUER, signing_keys[0], runtime_events)
    app = create_app(CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]),
                     auth_runtime=runtime, auth_session_factory=factory)
    with TestClient(app) as client:
        yield SimpleNamespace(db=db, factory=factory, client=client, session_events=session_events,
                              users=users, links=links, identities=identities,
                              signing_key=signing_keys[0], runtime_events=runtime_events)


def path(http, restaurant_id=None):
    identifier = http.db.restaurant_id if restaurant_id is None else restaurant_id
    return f"/api/v1/restaurants/{identifier}/inventory/low-stock"


def request(http, *, restaurant_id=None, params=None, body=None, expected_queries=2,
            url=None, actor="manager", token=None):
    """Capture only the endpoint; setup and snapshots are outside instrumentation."""
    engine = http.db.engine
    before = snapshot(engine)
    statements, report_attempts = [], []

    def capture(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)
        # A prior fault-injection listener may replace the executed SQL. Attribute
        # the report attempt using its original compilation, while still checking
        # the actual statement count/type and database error/recovery below.
        compiled = context.compiled
        report_attempts.append(compiled is not None and "low_stock_facts" in str(compiled))

    def forbidden(*args):
        raise AssertionError("Low-stock HTTP read must not flush or commit")

    event.listen(engine, "before_cursor_execute", capture)
    event.listen(http.factory.class_, "before_flush", forbidden)
    event.listen(http.factory.class_, "before_commit", forbidden)
    try:
        credential = (signed_access(http.signing_key, http.identities[actor])
                      if token is None else token)
        options = dict(params=params, headers={"Origin": ORIGIN,
                                              "Authorization": "Bearer " + credential})
        if body is not None:
            options["json"] = body
        response = http.client.request("GET", url or path(http, restaurant_id), **options)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
        event.remove(http.factory.class_, "before_flush", forbidden)
        event.remove(http.factory.class_, "before_commit", forbidden)
    assert len(statements) == expected_queries
    assert all(sql.lstrip().upper().startswith("SELECT") for sql in statements)
    if url is None and statements:
        assert "user_identity_links" in statements[0]
        assert sum(report_attempts) == int(expected_queries == 2)
    if url is None:
        assert response.headers["cache-control"] == "no-store"
    assert engine.pool.checkedout() == 0
    assert snapshot(engine) == before
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in response.headers
    return response


def test_http_exact_statuses_decimal_strings_nulls_timestamps_and_repeatability(http):
    response = request(http)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"restaurant_id", "calculation_basis", "ingredients"}
    assert body["restaurant_id"] == http.db.restaurant_id
    assert body["calculation_basis"] == "saved_stock_and_configured_thresholds"
    assert [row["ingredient_id"] for row in body["ingredients"]] == sorted(http.db.ids.values())
    expected = {
        "below": (True, "9.0000", "10.0000", "low_stock"),
        "boundary": (True, "10.0000", "10.0000", "low_stock"),
        "above": (True, "10.0001", "10.0000", "above_threshold"),
        "unknown_configured": (True, None, "10.0000", "unknown_stock"),
        "unconfigured": (True, "0.0000", None, "unconfigured"),
        "unknown_unconfigured": (True, None, None, "unknown_stock"),
        "inactive": (False, "5.0000", "0.0000", "inactive"),
        "zero": (True, "0.0000", "0.0000", "low_stock"),
        "inactive_missing": (False, None, None, "inactive"),
    }
    for row in body["ingredients"]:
        active, stock, threshold, status = expected[row["name"]]
        assert row == {
            "ingredient_id": http.db.ids[row["name"]], "name": row["name"],
            "unit": "grams", "is_active": active, "quantity_on_hand": stock,
            "stock_updated_at": "2026-01-15T18:00:00Z" if stock is not None else None,
            "threshold_quantity": threshold, "threshold_unit": "grams" if threshold is not None else None,
            "status": status,
        }
    assert request(http).json() == body
    opened = [session for action, session in http.session_events if action == "open"]
    closed = [session for action, session in http.session_events if action == "close"]
    assert len(opened) == len(closed) == 2 and opened == closed and opened[0] is not opened[1]


def test_foreign_scope_denied_but_each_authorized_membership_can_read(http):
    # Both existent and absent foreign IDs are denied without a target probe.
    for identifier in (2147483647, http.db.other_id, http.db.empty_id):
        denied = request(http, restaurant_id=identifier, expected_queries=1)
        assert denied.status_code == 403 and denied.json() == {"detail": "Access denied."}
    empty = request(http, restaurant_id=http.db.empty_id, actor="empty")
    assert empty.status_code == 200 and empty.json() == {
        "restaurant_id": http.db.empty_id,
        "calculation_basis": "saved_stock_and_configured_thresholds", "ingredients": [],
    }
    other = request(http, restaurant_id=http.db.other_id, actor="other")
    assert other.status_code == 200
    assert [row["ingredient_id"] for row in other.json()["ingredients"]] == [http.db.foreign_ingredient]
    assert other.json()["ingredients"][0]["status"] == "above_threshold"


@pytest.mark.parametrize("identifier", ["0", "-1", "2147483648", "abc", "1.5"])
def test_invalid_ids_execute_only_context_sql(http, identifier):
    response = request(http, restaurant_id=identifier, expected_queries=1)
    assert response.status_code == 422
    assert response.json() == {"detail": "Unsupported request input."}


@pytest.mark.parametrize("params", [
    {"restaurant_id": "2"}, {"ingredient_id": "1"}, {"start_date": "2026-01-15"},
    {"quantity_on_hand": "0"}, {"threshold_quantity": "0"}, {"status": "low_stock"},
    [("unit", "grams"), ("unit", "grams")], [("unit", "grams"), ("unit", "kg")],
])
def test_unsupported_and_repeated_queries_reject_before_report_sql(http, params):
    response = request(http, params=params, expected_queries=1)
    assert response.status_code == 422
    assert response.json() == {"detail": "Unsupported request input."}
    assert [action for action, _ in http.session_events] == ["open", "rollback", "close"]


def test_get_body_never_overrides_stock_policy_or_scope(http):
    normal = request(http).json()
    response = request(http, body={"restaurant_id": http.db.other_id,
        "quantity_on_hand": "0.0000", "threshold_quantity": "99999999.9999", "role": "owner"})
    assert response.status_code == 200 and response.json() == normal


@pytest.mark.parametrize("direction", ["foreign_child", "foreign_parent", "empty_parent"])
def test_foreign_balances_fail_whole_response_without_omission(http, direction, caplog):
    db = http.db
    restaurant_id, ingredient_id = (
        (db.other_id, db.ids["unknown_unconfigured"]) if direction == "foreign_child" else
        (db.restaurant_id if direction == "foreign_parent" else db.empty_id, db.foreign_ingredient)
    )
    with db.engine.begin() as c:
        c.execute(insert(Inventory).values(restaurant_id=restaurant_id, ingredient_id=ingredient_id,
            quantity_on_hand=Decimal("3"), updated_at=SAVED_AT))
    response = request(http, restaurant_id=db.empty_id if direction == "empty_parent" else db.restaurant_id,
                       actor="empty" if direction == "empty_parent" else "manager")
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to assess inventory low stock."}
    assert "InventoryLowStockConsistencyError" in caplog.text
    assert "ingredients" not in response.json()


@pytest.mark.parametrize("name", ["below", "inactive", "unknown_configured"])
def test_unit_mismatch_remains_error_even_inactive_or_without_stock(http, name):
    with http.db.engine.begin() as c:
        c.execute(update(Ingredient).where(Ingredient.id == http.db.ids[name]).values(unit="kilograms"))
    response = request(http)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to assess inventory low stock."}


def test_nan_saved_stock_returns_sanitized_failure(http):
    with http.db.engine.begin() as c:
        c.execute(update(Inventory).where(Inventory.id == http.db.balances["below"]).values(quantity_on_hand=Decimal("NaN")))
    response = request(http)
    assert response.status_code == 500 and response.json() == {"detail": "Unable to assess inventory low stock."}


def test_actual_database_error_cleans_session_and_next_request_recovers(http, caplog):
    fail_once = True

    def broken_statement(connection, cursor, statement, parameters, context, executemany):
        nonlocal fail_once
        if fail_once and "low_stock_facts" in statement:
            fail_once = False
            return "SELECT 1 / 0 /* private-error-marker */", ()
        return statement, parameters

    event.listen(http.db.engine, "before_cursor_execute", broken_statement, retval=True)
    try:
        failed = request(http)
        assert not fail_once and failed.status_code == 500
        assert failed.json() == {"detail": "Unable to assess inventory low stock."}
        assert "DataError" in caplog.text
        assert "private-error-marker" not in failed.text + caplog.text
        assert request(http).status_code == 200
    finally:
        event.remove(http.db.engine, "before_cursor_execute", broken_statement)
    opened = [session for action, session in http.session_events if action == "open"]
    closed = [session for action, session in http.session_events if action == "close"]
    assert len(opened) == len(closed) == 2 and opened == closed and opened[0] is not opened[1]


def test_existing_saved_inventory_route_keeps_its_original_shape(http):
    # This one compatibility case deliberately selects the legacy surface.
    # All protected report cases above/below retain the default safe app.
    legacy = create_legacy_development_app(
        CorsSettings(_env_file=None, cors_allowed_origins=[ORIGIN]))
    with TestClient(legacy) as client:
        legacy_http = SimpleNamespace(**vars(http))
        legacy_http.client = client
        response = request(
            legacy_http, url=f"/api/v1/restaurants/{http.db.restaurant_id}/inventory",
            expected_queries=2)
    assert response.status_code == 200 and len(response.json()) == len(http.db.balances)
    for row in response.json():
        assert set(row) == {"id", "restaurant_id", "ingredient_id", "quantity_on_hand", "updated_at"}
        assert row["restaurant_id"] == http.db.restaurant_id
        assert row["updated_at"] == "2026-01-15T18:00:00Z"


@pytest.mark.parametrize("actor", ["staff", "disabled", "inactive"])
def test_ineligible_identity_never_queries_report(http, actor):
    response = request(http, actor=actor, params={"role": "owner"}, expected_queries=1)
    assert response.status_code == 403 and response.json() == {"detail": "Access denied."}


def test_owner_and_manager_are_both_eligible(http):
    assert request(http, actor="owner").status_code == 200
    assert request(http, actor="manager").status_code == 200


def test_bad_signature_and_expiry_fail_without_database_session(http, signing_keys):
    bad = signed_access(signing_keys[1], http.identities["manager"])
    expired = signed_access(http.signing_key, http.identities["manager"], expired=True)
    for token in (bad, expired):
        response = request(http, token=token, params={"role": "owner"}, expected_queries=0)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
    assert not http.session_events


def test_role_activity_membership_and_link_are_resolved_again(http):
    assert request(http).status_code == 200
    with http.db.engine.begin() as connection:
        connection.execute(update(User).where(User.id == http.users["manager"]).values(role="staff"))
    assert request(http, expected_queries=1).status_code == 403
    with http.db.engine.begin() as connection:
        connection.execute(update(User).where(User.id == http.users["manager"]).values(
            role="manager", restaurant_id=http.db.other_id))
    assert request(http, expected_queries=1).status_code == 403
    assert request(http, restaurant_id=http.db.other_id).status_code == 200
    with http.db.engine.begin() as connection:
        connection.execute(update(User).where(User.id == http.users["manager"]).values(is_active=False))
    assert request(http, restaurant_id=http.db.other_id, expected_queries=1).status_code == 403
    with http.db.engine.begin() as connection:
        connection.execute(update(User).where(User.id == http.users["manager"]).values(is_active=True))
        connection.execute(update(UserIdentityLink).where(UserIdentityLink.id == http.links["manager"]).values(state="disabled"))
    assert request(http, restaurant_id=http.db.other_id, expected_queries=1).status_code == 403


@pytest.mark.parametrize("change", ["inactive", "reassigned"])
def test_admitted_read_may_finish_then_next_request_rechecks(http, monkeypatch, change):
    import app.api.inventory_low_stock as endpoint
    original = endpoint.get_inventory_low_stock
    before = snapshot(http.db.engine)
    changed = False

    def concurrent_change(session, restaurant_id):
        nonlocal changed
        if not changed:
            changed = True
            with http.db.engine.begin() as connection:
                values = ({"is_active": False} if change == "inactive"
                          else {"restaurant_id": http.db.other_id})
                connection.execute(update(User).where(User.id == http.users["manager"]).values(**values))
        return original(session, restaurant_id)

    monkeypatch.setattr(endpoint, "get_inventory_low_stock", concurrent_change)
    token = signed_access(http.signing_key, http.identities["manager"])
    response = http.client.get(path(http), headers={"Authorization": "Bearer " + token})
    assert changed and response.status_code == 200
    assert response.json()["restaurant_id"] == http.db.restaurant_id
    after = snapshot(http.db.engine)
    # The deliberately concurrent fixture mutation is the only allowed change.
    assert before[1] == after[1]
    assert {k: v for k, v in before[0].items() if k != "users"} == {
        k: v for k, v in after[0].items() if k != "users"}
    assert before[0]["users"] != after[0]["users"]
    assert request(http, expected_queries=1).status_code == 403
    if change == "reassigned":
        assert request(http, restaurant_id=http.db.other_id).status_code == 200
    assert http.db.engine.pool.checkedout() == 0
