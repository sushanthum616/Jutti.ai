"""Load the operator-selected, local Square Sandbox connection mappings."""

import json
import os
from pathlib import Path
import stat
from types import MappingProxyType
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr, TypeAdapter, field_validator

from app.schemas.ingredient import IngredientIdentifier
from app.schemas.restaurant import RestaurantCurrency, RestaurantTimezone


class SquareDemoConnection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)

    restaurant_id: IngredientIdentifier
    location_id: Annotated[str, Field(min_length=1, max_length=192, pattern=r"^[A-Za-z0-9_-]+$")]
    access_token: SecretStr
    timezone: RestaurantTimezone
    currency: RestaurantCurrency

    @field_validator("access_token")
    @classmethod
    def valid_token(cls, value: SecretStr) -> SecretStr:
        token = value.get_secret_value()
        if not 1 <= len(token) <= 2048 or any(not 33 <= ord(char) <= 126 for char in token):
            raise ValueError("Invalid Square Sandbox token format")
        return value


_CONNECTIONS = TypeAdapter(Annotated[list[SquareDemoConnection], Field(min_length=1, max_length=20)])
_MAX_BYTES = 64 * 1024


def _unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate configuration field")
        result[name] = value
    return result


def load_square_demo_connections(path: Path) -> MappingProxyType[int, SquareDemoConnection]:
    """Load one private JSON array without probing either external service."""
    try:
        if not path.is_absolute():
            raise ValueError
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(source.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                    or stat.S_IMODE(info.st_mode) != 0o600):
                raise ValueError
            body = source.read(_MAX_BYTES + 1)
        if len(body) > _MAX_BYTES:
            raise ValueError
        rows = _CONNECTIONS.validate_python(json.loads(body, object_pairs_hook=_unique_object))
        by_restaurant = {item.restaurant_id: item for item in rows}
        if len(by_restaurant) != len(rows) or len({item.location_id for item in rows}) != len(rows):
            raise ValueError
        return MappingProxyType(by_restaurant)
    except (ValueError, OSError, RecursionError):
        raise ValueError("Invalid private Square Sandbox configuration.") from None
