"""Two concurrent assistant-style read flows with signed synthetic credentials."""

import asyncio
from decimal import Decimal
from threading import Barrier

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.cognito_token_verifier import VerifiedCognitoIdentity
from app.main import create_app
from app.repositories import inventory_low_stock
from app.services import current_user
from test_current_user_api import no_network_or_database
from test_current_user_api_postgres import SyntheticRuntime, signed_access, signing_keys
from test_current_user_service import fact as context_fact
from test_inventory_low_stock_api import STAMP, fact as inventory_fact


ISSUER = "https://synthetic.example/pool"
MANAGERS = {11: "SyntheticManagerA", 22: "SyntheticManagerB"}
INGREDIENTS = {11: ("Synthetic rice", "4"), 22: ("Synthetic tomatoes", "10")}


def low_stock_path(restaurant_id):
    return f"/api/v1/restaurants/{restaurant_id}/inventory/low-stock"


def test_concurrent_managers_get_only_their_saved_low_stock(monkeypatch, signing_keys):
    engine = create_engine("sqlite://")  # Sessions exist, connections are forbidden.
    same_phase = Barrier(2, timeout=5)
    report_scopes = []
    restaurant_by_subject = {subject: identifier for identifier, subject in MANAGERS.items()}

    def read_context(session, issuer, subject):
        restaurant_id = restaurant_by_subject[subject]
        session.info["verified_restaurant"] = restaurant_id
        same_phase.wait()
        return [context_fact(
            issuer=issuer, subject=subject, restaurant_id=restaurant_id,
            user_restaurant_id=restaurant_id, link_user_id=restaurant_id,
            user_id=restaurant_id, restaurant_name=f"Synthetic restaurant {restaurant_id}",
        )]

    def read_inventory(session, restaurant_id):
        assert session.info["verified_restaurant"] == restaurant_id
        report_scopes.append(restaurant_id)
        name, quantity = INGREDIENTS[restaurant_id]
        base = {"selected_restaurant_id": restaurant_id, "restaurant_id": restaurant_id}
        return [
            inventory_fact("ingredient", **base, row_id=restaurant_id, name=name,
                           unit="grams", is_active=True),
            inventory_fact("inventory", **base, row_id=1, ingredient_id=restaurant_id,
                           quantity_on_hand=Decimal(quantity), updated_at=STAMP),
            inventory_fact("threshold", **base, row_id=1, ingredient_id=restaurant_id,
                           threshold_quantity=Decimal("5"), unit="grams"),
        ]

    monkeypatch.setattr(current_user, "get_current_user_rows", read_context)
    monkeypatch.setattr(inventory_low_stock, "get_inventory_low_stock_rows", read_inventory)
    key = signing_keys[0]
    app = create_app(auth_runtime=SyntheticRuntime(ISSUER, key, []),
                     auth_session_factory=lambda: Session(engine))

    def headers(restaurant_id, *, expired=False):
        identity = VerifiedCognitoIdentity(ISSUER, MANAGERS[restaurant_id])
        token = signed_access(key, identity, expired=expired)
        return {"Authorization": f"Bearer {token}"}

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            async def manager_flow(home, foreign):
                credential = headers(home)
                account = await client.get("/api/v1/auth/me", headers=credential)
                assert account.status_code == 200
                assert account.json()["user"]["role"] == "manager"
                assert account.json()["restaurant"]["id"] == home

                stock = await client.get(low_stock_path(account.json()["restaurant"]["id"]),
                                         headers=credential)
                assert stock.status_code == 200
                assert stock.headers["cache-control"] == "no-store"
                report = stock.json()
                assert report["restaurant_id"] == home
                assert [(row["name"], row["quantity_on_hand"], row["status"])
                        for row in report["ingredients"]] == [
                    ("Synthetic rice", "4.0000", "low_stock") if home == 11
                    else ("Synthetic tomatoes", "10.0000", "above_threshold")
                ]

                foreign_stock = await client.get(low_stock_path(foreign), headers=credential)
                assert foreign_stock.status_code == 403
                assert foreign_stock.json() == {"detail": "Access denied."}

            await asyncio.gather(manager_flow(11, 22), manager_flow(22, 11))

            for path in ("/api/v1/auth/me", low_stock_path(11)):
                for credential in ({}, headers(11, expired=True)):
                    rejected = await client.get(path, headers=credential)
                    assert rejected.status_code == 401
                    assert rejected.headers["www-authenticate"] == "Bearer"

    try:
        asyncio.run(exercise())
    finally:
        engine.dispose()
    assert sorted(report_scopes) == [11, 22]
