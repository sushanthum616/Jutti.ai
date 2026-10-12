"""Compact immutable database context; no durable authorization grant."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator

from app.schemas.ingredient import IngredientIdentifier
from app.schemas.restaurant import RestaurantCurrency, RestaurantTimezone


class _ContextModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    @field_validator("name", check_fields=False)
    @classmethod
    def require_nonblank_name(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("Invalid stored name")
        return value


class CurrentUserUser(_ContextModel):
    id: IngredientIdentifier
    name: Annotated[StrictStr, Field(min_length=1, max_length=150)]
    role: Literal["owner", "manager", "staff"]


class CurrentUserRestaurant(_ContextModel):
    id: IngredientIdentifier
    name: Annotated[StrictStr, Field(min_length=1, max_length=150)]
    currency: RestaurantCurrency
    timezone: RestaurantTimezone


class CurrentUserRead(_ContextModel):
    user: CurrentUserUser
    restaurant: CurrentUserRestaurant
