from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .inventory import ModelQuantity, PositiveId, Quantity

# Backend contracts (backend/app/schemas): mirrored strictly so a changed response
# fails loudly instead of feeding the model guessed data.


class Restaurant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: PositiveId
    name: Annotated[str, Field(max_length=150)]
    currency: str
    timezone: str
    created_at: AwareDatetime


class MenuItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: PositiveId
    restaurant_id: PositiveId
    name: Annotated[str, Field(max_length=150)]
    category: str
    price: Decimal
    is_active: bool


class PlannedItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    menu_item_id: PositiveId
    quantity: Annotated[int, Field(gt=0)]


class ShortageIngredient(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ingredient_id: PositiveId
    name: str
    unit: str
    required_quantity: Quantity
    quantity_on_hand: Quantity | None
    shortage_quantity: Quantity | None
    stock_updated_at: AwareDatetime | None
    status: Literal["sufficient", "shortage", "unknown_stock"]


class ShortagePreview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[PlannedItem]
    restaurant_id: PositiveId
    calculation_basis: Literal["current_recipes_and_saved_stock"]
    ingredients: list[ShortageIngredient]


# The ML export (ml/src/export_takeaway_v3.py). Only the fields this tool reads;
# other fields are ignored.


class ForecastRow(BaseModel):
    restaurant_key: str
    menu_item_key: str
    date: date
    weekday: str
    model_prediction: Annotated[float, Field(ge=0)]
    # What this dish actually sold on the same weekday one week before `date`
    # (the export's seasonal-naive baseline), so a forecast has a like-for-like comparison.
    baseline_prediction: Annotated[float, Field(ge=0)]


class ForecastRestaurant(BaseModel):
    restaurant_key: str
    name: str


class ForwardForecast(BaseModel):
    origin_date: date
    restaurants: list[ForecastRestaurant]
    rows: Annotated[list[ForecastRow], Field(min_length=1)]


class ForecastItem(BaseModel):
    restaurant_key: str
    menu_item_key: str
    name: str


class ForecastExport(BaseModel):
    model_version: Literal["takeaway-horizon-rf-v3"]
    production_ready: Literal[False]
    items: list[ForecastItem]
    forward: ForwardForecast


# What check_forecast_shortages returns to the model.


class ShortIngredient(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ingredient: str
    unit: str
    needed: ModelQuantity
    on_hand: ModelQuantity
    short_by: ModelQuantity


class ForecastShortages(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restaurant: str
    forecast_made_from_sales_up_to: date
    first_day: date
    last_day: date
    dishes_planned: int
    dishes_not_on_menu: list[str]
    short: list[ShortIngredient]
    unknown_stock: list[str]
    enough_count: int
    summary: str
    limits: str


# What get_demand_forecast returns to the model.


class DayDemand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    weekday: str
    predicted_portions: int
    same_weekday_last_week: int
    # None when nothing sold a week earlier (a percentage of zero is meaningless).
    change_percent: int | None


class DishDemand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish: str
    portions: int


class DemandForecast(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restaurant: str
    forecast_made_from_sales_up_to: date
    dishes_covered: int
    days: Annotated[list[DayDemand], Field(min_length=1)]
    busiest_day: date
    quietest_day: date
    busiest_day_top_dishes: list[DishDemand]
    summary: str
    limits: str
