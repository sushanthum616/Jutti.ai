import json
from datetime import date

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.evidence import build_evidence
from agents.manager_graph import note_forecast_limits
from agents.tools.readiness_tools import (
    check_forecast_shortages,
    forecast_shortages_for,
)

NAME = "Takeaway R1 (replayed 2015-2019 history)"
TODAY = date(2026, 12, 5)


def _row(key, day, units, restaurant="r1"):
    return {"restaurant_key": restaurant, "menu_item_key": key, "date": day, "weekday": "x",
            "horizon": 1, "baseline_prediction": 1.0, "model_prediction": units}


FORECAST = {
    "model_version": "takeaway-horizon-rf-v3",
    "production_ready": False,
    "items": [
        {"restaurant_key": "r1", "menu_item_key": "naan", "name": "Naan"},
        {"restaurant_key": "r1", "menu_item_key": "dal", "name": "Tarka Dal"},
        {"restaurant_key": "r2", "menu_item_key": "naan2", "name": "Naan"},
    ],
    "forward": {
        "origin_date": "2026-12-05",
        "restaurants": [{"restaurant_key": "r1", "name": NAME},
                        {"restaurant_key": "r2", "name": "Takeaway R2"}],
        "rows": [_row("naan", "2026-12-06", 2.2), _row("naan", "2026-12-12", 3.1),
                 _row("dal", "2026-12-06", 1.0), _row("naan2", "2026-12-06", 40.0, "r2")],
    },
}
RESTAURANT = {"id": 1, "name": NAME, "currency": "USD", "timezone": "America/Los_Angeles",
              "created_at": "2023-01-03T22:42:00Z"}
MENU = [{"id": 7, "restaurant_id": 1, "name": "Naan", "category": "takeaway", "price": "1.95",
         "is_active": True}]


def _preview(items):
    return {
        "items": items, "restaurant_id": 1, "calculation_basis": "current_recipes_and_saved_stock",
        "ingredients": [
            {"ingredient_id": 1, "name": "Flour", "unit": "grams", "required_quantity": "600.0000",
             "quantity_on_hand": "450.0000", "shortage_quantity": "150.0000",
             "stock_updated_at": "2026-12-05T20:00:00Z", "status": "shortage"},
            {"ingredient_id": 2, "name": "Butter", "unit": "grams", "required_quantity": "60.0000",
             "quantity_on_hand": "900.0000", "shortage_quantity": "0.0000",
             "stock_updated_at": "2026-12-05T20:00:00Z", "status": "sufficient"},
        ],
    }


def backend(seen=None, preview=None, restaurant=RESTAURANT):
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path.endswith("/inventory/shortages/preview"):
            body = json.loads(request.content)
            if seen is not None:
                seen.append(body)
            return httpx.Response(200, json=preview or _preview(body["items"]))
        if path.endswith("/menu-items"):
            return httpx.Response(200, json=MENU)
        if path.endswith("/restaurants/1"):
            return httpx.Response(200, json=restaurant)
        return httpx.Response(404, json={"detail": "Not Found"})

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def export(tmp_path):
    path = tmp_path / "summary.json"
    path.write_text(json.dumps(FORECAST))
    return path


def run(export, last_day=None, today=TODAY, **kwargs):
    return forecast_shortages_for(last_day, today=today, client=backend(**kwargs), path=export)


def test_plans_whole_portions_from_the_forecast_and_reports_backend_shortages(export):
    seen = []
    result = run(export, seen=seen)

    # Naan: 2.2 + 3.1 = 5.3 -> 6 portions. Tarka Dal isn't on the saved menu; r2 is never mixed in.
    assert seen == [{"items": [{"menu_item_id": 7, "quantity": 6}]}]
    assert result["dishes_planned"] == 1
    assert result["dishes_not_on_menu"] == ["Tarka Dal"]
    assert result["short"] == [
        {"ingredient": "Flour", "unit": "grams", "needed": "600", "on_hand": "450", "short_by": "150"}
    ]
    assert result["enough_count"] == 1
    assert result["summary"] == (
        f"{NAME}: 1 ingredient will run short by Saturday, Dec 12, 2026, if the forecast for "
        "Dec 6 – Dec 12, 2026 (1 dish) comes true: Flour (short by 150 grams; needs 600, has 450)."
    )
    assert "Research forecast" in result["limits"]


def test_last_day_narrows_the_plan_and_must_be_a_forecast_day(export):
    seen = []
    run(export, last_day="2026-12-06", seen=seen)
    assert seen == [{"items": [{"menu_item_id": 7, "quantity": 3}]}]  # 2.2 -> 3

    assert run(export, last_day="2026-12-25")["error"] == "invalid_request"
    assert run(export, last_day="Saturday")["error"] == "invalid_request"


@pytest.mark.parametrize("change, reason", [
    ({"today": date(2026, 12, 13)}, "out of date"),
    ({"restaurant": {**RESTAURANT, "name": "Another restaurant"}}, "no demand forecast for this restaurant"),
    ({"preview": {"unexpected": True}}, "malformed"),
])
def test_explains_instead_of_guessing(export, change, reason):
    result = run(export, **change)
    assert result["error"] == "data_unavailable"
    assert reason in result["detail"]


def test_missing_or_non_v3_export_is_unavailable(tmp_path, export):
    missing = forecast_shortages_for(None, today=TODAY, client=backend(), path=tmp_path / "none.json")
    assert "export_takeaway_v3" in missing["detail"]

    export.write_text(json.dumps({**FORECAST, "model_version": "takeaway-observed-rf-v1"}))
    assert "not a valid v3 forecast" in run(export)["detail"]


def test_evidence_comes_from_the_tool_result(export):
    result = run(export)
    message = ToolMessage(content=json.dumps(result), name=check_forecast_shortages.name, tool_call_id="1")
    cards = [(c.label, c.value, c.href) for c in build_evidence([message])]
    assert cards == [
        ("Research demand forecast · Dec 6 – Dec 12, 2026", "1 dish", "/forecast"),
        ("Flour · short by Sat (needs 600, has 450 grams)", "150 grams", "/inventory/live"),
    ]


def test_answers_always_carry_the_forecast_limits(export):
    result = run(export)
    tool = ToolMessage(content=json.dumps(result), name=check_forecast_shortages.name, tool_call_id="1")
    history = [HumanMessage("What runs short by Saturday?"), tool]
    noted = note_forecast_limits(AIMessage("Flour runs short."), history)
    assert noted == f"Flour runs short.\n\nNote: {result['limits']}"
    # No forecast used this turn: the answer is left alone.
    assert note_forecast_limits(AIMessage("Hello."), [HumanMessage("Hi")]) is None
