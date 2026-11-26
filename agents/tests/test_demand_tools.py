"""get_demand_forecast: how busy each forecast day will be, from the v3 export.

The export's forward rows carry, per dish and day, the model's prediction and the
baseline: what that dish actually sold on the same weekday one week earlier. The
tool sums both over the restaurant's forecast dishes, so "how busy will Saturday
be?" gets a forecast and a like-for-like comparison, with no date math in the model.
"""

import json
from datetime import date

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agents.evidence import build_evidence
from agents.manager_graph import TOOLS, note_forecast_limits
from agents.streaming import step_label
from agents.tools.demand_tools import demand_forecast_for, get_demand_forecast

NAME = "Takeaway R2 (replayed 2015-2019 history)"
TODAY = date(2026, 12, 5)


def _row(key, day, weekday, predicted, last_week, restaurant="r2"):
    return {"restaurant_key": restaurant, "menu_item_key": key, "date": day, "weekday": weekday,
            "horizon": 1, "baseline_prediction": last_week, "model_prediction": predicted}


FORECAST = {
    "model_version": "takeaway-horizon-rf-v3",
    "production_ready": False,
    "items": [
        {"restaurant_key": "r2", "menu_item_key": "naan", "name": "Naan"},
        {"restaurant_key": "r2", "menu_item_key": "rice", "name": "Pilau Rice"},
        {"restaurant_key": "r2", "menu_item_key": "bhaji", "name": "Onion Bhaji"},
        {"restaurant_key": "r1", "menu_item_key": "other", "name": "Plain Papadum"},
    ],
    "forward": {
        "origin_date": "2026-12-05",
        "restaurants": [{"restaurant_key": "r1", "name": "Takeaway R1"},
                        {"restaurant_key": "r2", "name": NAME}],
        "rows": [
            # Sunday: 10.4 + 5.2 + 1.1 = 16.7 -> 17; last week 12 + 6 + 2 = 20
            _row("naan", "2026-12-06", "Sunday", 10.4, 12.0),
            _row("rice", "2026-12-06", "Sunday", 5.2, 6.0),
            _row("bhaji", "2026-12-06", "Sunday", 1.1, 2.0),
            # Monday: 3.2 + 2.1 + 0.4 = 5.7 -> 6; last week 4 + 2 + 0 = 6
            _row("naan", "2026-12-07", "Monday", 3.2, 4.0),
            _row("rice", "2026-12-07", "Monday", 2.1, 2.0),
            _row("bhaji", "2026-12-07", "Monday", 0.4, 0.0),
            # Saturday: 20.6 + 14.3 + 6.0 = 40.9 -> 41; last week 18 + 12 + 5 = 35
            _row("naan", "2026-12-12", "Saturday", 20.6, 18.0),
            _row("rice", "2026-12-12", "Saturday", 14.3, 12.0),
            _row("bhaji", "2026-12-12", "Saturday", 6.0, 5.0),
            # Another restaurant's rows are never mixed in.
            _row("other", "2026-12-12", "Saturday", 500.0, 500.0, restaurant="r1"),
        ],
    },
}
RESTAURANT = {"id": 2, "name": NAME, "currency": "USD", "timezone": "America/Los_Angeles",
              "created_at": "2023-04-20T02:14:00Z"}


def backend(restaurant=RESTAURANT):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/restaurants/2"):
            return httpx.Response(200, json=restaurant)
        return httpx.Response(404, json={"detail": "Not Found"})

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def restaurant_two(monkeypatch):
    monkeypatch.setenv("RESTROPILOT_RESTAURANT_ID", "2")


@pytest.fixture
def export(tmp_path):
    path = tmp_path / "summary.json"
    path.write_text(json.dumps(FORECAST))
    return path


def run(export, today=TODAY, **kwargs):
    return demand_forecast_for(today=today, client=backend(**kwargs), path=export)


def test_sums_each_day_over_the_restaurants_forecast_dishes(export):
    result = run(export)

    assert result["restaurant"] == NAME
    assert result["dishes_covered"] == 3
    assert result["days"] == [
        {"date": "2026-12-06", "weekday": "Sunday", "predicted_portions": 17,
         "same_weekday_last_week": 20, "change_percent": -15},
        {"date": "2026-12-07", "weekday": "Monday", "predicted_portions": 6,
         "same_weekday_last_week": 6, "change_percent": 0},
        {"date": "2026-12-12", "weekday": "Saturday", "predicted_portions": 41,
         "same_weekday_last_week": 35, "change_percent": 17},
    ]


def test_names_the_busiest_and_quietest_days_and_the_busiest_days_top_dishes(export):
    result = run(export)

    assert result["busiest_day"] == "2026-12-12"
    assert result["quietest_day"] == "2026-12-07"
    assert result["busiest_day_top_dishes"] == [
        {"dish": "Naan", "portions": 21},
        {"dish": "Pilau Rice", "portions": 14},
        {"dish": "Onion Bhaji", "portions": 6},
    ]


def test_summary_reads_as_a_sentence_the_model_can_repeat(export):
    summary = run(export)["summary"]

    assert summary.startswith(f"{NAME}: research forecast for its 3 forecast dishes, Dec 6 – Dec 12, 2026.")
    assert "Busiest: Saturday, Dec 12, 2026, about 41 portions (35 the same weekday a week earlier, +17%)." in summary
    assert "Quietest: Monday, Dec 7, 2026, about 6 portions." in summary
    assert "Top dishes that day: Naan 21, Pilau Rice 14, Onion Bhaji 6." in summary
    assert "By day: Sun 17, Mon 6, Sat 41." in summary


def test_change_is_left_out_when_nothing_sold_a_week_earlier(export):
    rows = [_row("naan", "2026-12-06", "Sunday", 4.0, 0.0)]
    export.write_text(json.dumps({**FORECAST, "forward": {**FORECAST["forward"], "rows": rows}}))

    day = run(export)["days"][0]
    assert day["same_weekday_last_week"] == 0
    assert day["change_percent"] is None


@pytest.mark.parametrize("change, reason", [
    ({"today": date(2026, 12, 13)}, "out of date"),
    ({"restaurant": {**RESTAURANT, "name": "Another restaurant"}}, "no demand forecast for this restaurant"),
])
def test_explains_instead_of_guessing(export, change, reason):
    result = run(export, **change)

    assert result["error"] == "data_unavailable"
    assert reason in result["detail"]


def test_missing_export_is_unavailable(tmp_path):
    result = demand_forecast_for(today=TODAY, client=backend(), path=tmp_path / "none.json")

    assert result["error"] == "data_unavailable"
    assert "export_takeaway_v3" in result["detail"]


def test_carries_the_research_forecast_limits(export):
    assert "Research forecast" in run(export)["limits"]


def test_evidence_shows_each_day_with_last_weeks_figure(export):
    message = ToolMessage(content=json.dumps(run(export)), name=get_demand_forecast.name, tool_call_id="1")
    cards = [(c.label, c.value, c.href) for c in build_evidence([message])]

    assert cards == [
        ("Forecast · Sun, Dec 6 (week before: 20)", "17 portions", "/forecast"),
        ("Forecast · Mon, Dec 7 (week before: 6)", "6 portions", "/forecast"),
        ("Forecast · Sat, Dec 12 (week before: 35)", "41 portions", "/forecast"),
    ]


def test_answer_gets_the_forecast_limits_appended(export):
    result = run(export)
    history = [
        HumanMessage("How busy will Saturday be?"),
        AIMessage("", tool_calls=[{"name": get_demand_forecast.name, "args": {}, "id": "1"}]),
        ToolMessage(content=json.dumps(result), name=get_demand_forecast.name, tool_call_id="1"),
    ]

    noted = note_forecast_limits(AIMessage("About 41 portions on Saturday."), history)
    assert noted.endswith(f"Note: {result['limits']}")


def test_the_agent_can_call_it_and_shows_a_step_label():
    assert get_demand_forecast.name in {tool.name for tool in TOOLS}
    assert get_demand_forecast.args == {}
    assert step_label(get_demand_forecast.name, {}) == "Checking the demand forecast"
