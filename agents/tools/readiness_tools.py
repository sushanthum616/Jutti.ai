"""check_forecast_shortages: which ingredients run short over the forecast days.

The plan is the exported demand forecast (ml/src/export_takeaway_v3.py): each
forecast dish's predicted units from the first forecast day through last_day,
rounded up to whole portions. The backend's own shortage preview then applies
current recipes and saved stock, so the numbers come from the same calculation
as the Shortages page. The restaurant comes from configuration; the model only
picks an optional last day. Nothing is reserved, deducted or ordered.
"""

import logging
import math
import os
from collections import defaultdict
from datetime import date
from pathlib import Path

import httpx
from langchain_core.tools import tool
from pydantic import ValidationError

from ..formatting import format_date_range, format_quantity
from ..schemas.readiness import (
    ForecastExport,
    ForecastShortages,
    MenuItem,
    Restaurant,
    ShortagePreview,
    ShortIngredient,
)
from .backend import (
    BackendFailure,
    get_json,
    invalid_request,
    post_json,
    restaurant_id,
    unavailable,
)
from .periods import restaurant_today

logger = logging.getLogger(__name__)

DATA_NAME = "The ingredient forecast"
SERVICE = "inventory service"
REPO = Path(__file__).resolve().parents[2]
DEFAULT_FORECAST_PATH = REPO / "frontend/public/takeaway/summary.json"
EXPORT_HINT = "no exported demand forecast was found (run python -m ml.src.export_takeaway_v3)"
LIMITS = (
    "Research forecast (not production-ready) built from replayed 2015-2019 takeaway "
    "orders with demo-shifted dates. It covers the best-selling forecast dishes only, "
    "assumes no deliveries before the last day, and uses current recipes and saved stock."
)


def forecast_path() -> Path:
    return Path(os.environ.get("RESTROPILOT_FORECAST_PATH", DEFAULT_FORECAST_PATH))


def load_forecast(path: Path | None = None) -> ForecastExport:
    try:
        text = (path or forecast_path()).read_text()
    except OSError:
        raise BackendFailure(unavailable(DATA_NAME, EXPORT_HINT)) from None
    try:
        return ForecastExport.model_validate_json(text)
    except ValidationError as exc:
        logger.warning("Forecast export was malformed or not v3 (%s)", type(exc).__name__)
        raise BackendFailure(unavailable(DATA_NAME, "the exported forecast is not a valid v3 forecast")) from None


def require_current(dates: list[date], today: date | None = None) -> None:
    """Raise BackendFailure if the forecast's last day has already passed."""
    if (today or restaurant_today()) > dates[-1]:
        raise BackendFailure(unavailable(
            DATA_NAME, f"the exported forecast ended on {dates[-1]}, so it is out of date"
        ))


def forecast_restaurant(forecast: ForecastExport, client: httpx.Client | None) -> tuple[int, Restaurant, str]:
    """The configured restaurant (id, record) and its key in the forecast export.

    Matched by the restaurant's saved name, so the export's two restaurants are never
    mixed up. Raises BackendFailure with the result to return.
    """
    scope = restaurant_id(DATA_NAME)
    try:
        restaurant = Restaurant.model_validate(
            get_json(f"/restaurants/{scope}", data_name=DATA_NAME, service=SERVICE, client=client)
        )
    except ValidationError as exc:
        raise _malformed(exc) from None
    key = next((r.restaurant_key for r in forecast.forward.restaurants
                if r.name == restaurant.name.strip()), None)
    if key is None:
        raise BackendFailure(unavailable(DATA_NAME, "there is no demand forecast for this restaurant"))
    return scope, restaurant, key


def _malformed(exc: Exception) -> BackendFailure:
    logger.warning("Shortage data was malformed (%s)", type(exc).__name__)
    return BackendFailure(unavailable(DATA_NAME, f"the {SERVICE} returned malformed data"))


def _plan(forecast: ForecastExport, key: str, last: date, menu: list[MenuItem]):
    totals: dict[str, float] = defaultdict(float)
    for row in forecast.forward.rows:
        if row.restaurant_key == key and row.date <= last:
            totals[row.menu_item_key] += row.model_prediction
    ids = {item.name: item.id for item in menu}
    plan, missing = [], []
    for item in forecast.items:
        portions = math.ceil(totals.get(item.menu_item_key, 0))
        if item.restaurant_key != key or portions < 1:
            continue
        if item.name in ids:
            plan.append({"menu_item_id": ids[item.name], "quantity": portions})
        else:
            missing.append(item.name)
    return plan, missing


def dishes(count: int) -> str:
    return f"{count} dish{'es' if count != 1 else ''}"


def _summary(name: str, first: date, last: date, short: list[ShortIngredient], unknown: list[str],
             count: int) -> str:
    period = format_date_range(first, last)
    if short:
        parts = [f"{s.ingredient} (short by {format_quantity(s.short_by)} {s.unit}; needs "
                 f"{format_quantity(s.needed)}, has {format_quantity(s.on_hand)})" for s in short]
        text = (f"{name}: {len(short)} ingredient{'s' if len(short) != 1 else ''} will run short "
                f"by {last:%A}, {format_date_range(last, last)}, if the forecast for {period} "
                f"({dishes(count)}) comes true: {'; '.join(parts)}.")
    else:
        text = (f"{name}: saved stock covers the forecast for {period} ({dishes(count)}); "
                f"no ingredient runs short by {last:%A}.")
    if unknown:
        text += f" Stock is unknown (no saved balance) for: {', '.join(unknown)}."
    return text


def forecast_shortages_for(
    last_day: str | None = None,
    today: date | None = None,
    client: httpx.Client | None = None,
    path: Path | None = None,
) -> dict:
    try:
        forecast = load_forecast(path)
        dates = sorted({row.date for row in forecast.forward.rows})
        if last_day is None:
            last = dates[-1]
        else:
            try:
                last = date.fromisoformat(last_day)
            except ValueError:
                last = None
            if last not in dates:
                return invalid_request(
                    f"last_day must be one of the forecast days, {dates[0]} to {dates[-1]} "
                    "(YYYY-MM-DD), or left out for the whole forecast."
                )
        require_current(dates, today)
        scope, restaurant, key = forecast_restaurant(forecast, client)

        try:
            menu = [MenuItem.model_validate(m) for m in get_json(
                f"/restaurants/{scope}/menu-items", data_name=DATA_NAME, service=SERVICE, client=client
            )]
        except (ValidationError, TypeError) as exc:
            raise _malformed(exc) from None
        plan, missing = _plan(forecast, key, last, menu)
        if not plan:
            return unavailable(DATA_NAME, "none of the forecast dishes are on this restaurant's saved menu")

        try:
            preview = ShortagePreview.model_validate(post_json(
                f"/restaurants/{scope}/inventory/shortages/preview", {"items": plan},
                data_name=DATA_NAME, service=SERVICE, client=client,
            ))
        except ValidationError as exc:
            raise _malformed(exc) from None
    except BackendFailure as failure:
        return failure.result

    short = [
        ShortIngredient(ingredient=i.name, unit=i.unit, needed=i.required_quantity,
                        on_hand=i.quantity_on_hand, short_by=i.shortage_quantity)
        for i in preview.ingredients if i.status == "shortage"
    ]
    short.sort(key=lambda s: s.short_by / s.needed, reverse=True)
    unknown = [i.name for i in preview.ingredients if i.status == "unknown_stock"]
    first = dates[0]
    return ForecastShortages(
        restaurant=restaurant.name,
        forecast_made_from_sales_up_to=forecast.forward.origin_date,
        first_day=first,
        last_day=last,
        dishes_planned=len(plan),
        dishes_not_on_menu=missing,
        short=short,
        unknown_stock=unknown,
        enough_count=sum(i.status == "sufficient" for i in preview.ingredients),
        summary=_summary(restaurant.name, first, last, short, unknown, len(plan)),
        limits=LIMITS,
    ).model_dump(mode="json")


@tool(parse_docstring=True)
def check_forecast_shortages(last_day: str | None = None) -> dict:
    """Check which ingredients will run short over the coming days if the demand forecast comes true.

    It answers stock questions only. For how busy the coming days will be, use get_demand_forecast.

    Use this when the manager asks what will run out or run short, whether there is enough stock for the coming days, the weekend or Saturday, or what to order. It uses the restaurant's demand forecast, current recipes and saved stock.

    Args:
        last_day: Optional last forecast day to check through, formatted YYYY-MM-DD. Leave it out to check through the end of the forecast (the coming Saturday).
    """
    return forecast_shortages_for(last_day)
