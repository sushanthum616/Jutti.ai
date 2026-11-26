"""get_demand_forecast: how busy each forecast day will be.

Reads the exported v3 demand forecast (ml/src/export_takeaway_v3.py). For each
forecast day it sums the restaurant's forecast dishes: the model's predicted
portions, and the export's baseline, which is what those dishes actually sold on
the same weekday one week earlier. Everything is computed here, so the model only
reads the result: it never does date math or adds up portions itself.

The forecast covers the restaurant's best-selling dishes, not every order, so this
answers "how busy" in portions of those dishes, never in orders or customers.
"""

from collections import defaultdict
from datetime import date
from pathlib import Path

import httpx
from langchain_core.tools import tool

from ..formatting import format_date_range
from ..schemas.readiness import DayDemand, DemandForecast, DishDemand, ForecastExport
from .backend import BackendFailure
from .readiness_tools import LIMITS, forecast_restaurant, load_forecast, require_current

TOP_DISHES = 3


def _change_percent(predicted: int, last_week: int) -> int | None:
    if last_week == 0:
        return None
    return round((predicted - last_week) / last_week * 100)


def _days(forecast: ForecastExport, key: str) -> list[DayDemand]:
    predicted: dict[date, float] = defaultdict(float)
    last_week: dict[date, float] = defaultdict(float)
    weekdays: dict[date, str] = {}
    for row in forecast.forward.rows:
        if row.restaurant_key != key:
            continue
        predicted[row.date] += row.model_prediction
        last_week[row.date] += row.baseline_prediction
        weekdays[row.date] = row.weekday
    days = []
    for day in sorted(predicted):
        portions, before = round(predicted[day]), round(last_week[day])
        days.append(DayDemand(date=day, weekday=weekdays[day], predicted_portions=portions,
                              same_weekday_last_week=before,
                              change_percent=_change_percent(portions, before)))
    return days


def _top_dishes(forecast: ForecastExport, key: str, day: date) -> list[DishDemand]:
    names = {item.menu_item_key: item.name for item in forecast.items if item.restaurant_key == key}
    rows = [row for row in forecast.forward.rows
            if row.restaurant_key == key and row.date == day and row.menu_item_key in names]
    rows.sort(key=lambda row: row.model_prediction, reverse=True)
    return [DishDemand(dish=names[row.menu_item_key], portions=round(row.model_prediction))
            for row in rows[:TOP_DISHES]]


def _day_text(day: DayDemand) -> str:
    return f"{day.weekday}, {format_date_range(day.date, day.date)}"


def _summary(name: str, dishes: int, days: list[DayDemand], busiest: DayDemand, quietest: DayDemand,
             top: list[DishDemand]) -> str:
    period = format_date_range(days[0].date, days[-1].date)
    text = f"{name}: research forecast for its {dishes} forecast dishes, {period}."
    busy = f" Busiest: {_day_text(busiest)}, about {busiest.predicted_portions} portions"
    if busiest.change_percent is not None:
        busy += (f" ({busiest.same_weekday_last_week} the same weekday a week earlier, "
                 f"{busiest.change_percent:+d}%)")
    text += busy + "."
    text += f" Quietest: {_day_text(quietest)}, about {quietest.predicted_portions} portions."
    if top:
        text += " Top dishes that day: " + ", ".join(f"{d.dish} {d.portions}" for d in top) + "."
    text += " By day: " + ", ".join(f"{d.weekday[:3]} {d.predicted_portions}" for d in days) + "."
    return text


def demand_forecast_for(
    today: date | None = None,
    client: httpx.Client | None = None,
    path: Path | None = None,
) -> dict:
    try:
        forecast = load_forecast(path)
        require_current(sorted({row.date for row in forecast.forward.rows}), today)
        _, restaurant, key = forecast_restaurant(forecast, client)
    except BackendFailure as failure:
        return failure.result

    days = _days(forecast, key)
    busiest = max(days, key=lambda d: d.predicted_portions)
    quietest = min(days, key=lambda d: d.predicted_portions)
    top = _top_dishes(forecast, key, busiest.date)
    dishes = len({row.menu_item_key for row in forecast.forward.rows if row.restaurant_key == key})
    return DemandForecast(
        restaurant=restaurant.name,
        forecast_made_from_sales_up_to=forecast.forward.origin_date,
        dishes_covered=dishes,
        days=days,
        busiest_day=busiest.date,
        quietest_day=quietest.date,
        busiest_day_top_dishes=top,
        summary=_summary(restaurant.name, dishes, days, busiest, quietest, top),
        limits=LIMITS,
    ).model_dump(mode="json")


@tool(parse_docstring=True)
def get_demand_forecast() -> dict:
    """Forecast how busy each of the coming days will be, from the restaurant's demand forecast.

    Use this when the manager asks how busy a coming day (such as Saturday) or the coming week will be, which day will be busiest or quietest, or how much demand to expect. It returns predicted portions of the restaurant's best-selling dishes for each forecast day, compared with what the same dishes sold on the same weekday a week earlier, plus the busiest day's top dishes. It does not count orders or customers, and it does not check stock.
    """
    return demand_forecast_for()
