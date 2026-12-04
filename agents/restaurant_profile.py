"""The configured restaurant's saved name, for the system prompt.

The agent reads data for one restaurant only. Without its name in the prompt the
model accepted questions about another restaurant and labelled this one's numbers
with that name (M5 QA 2026-12-03: "sales at Takeaway R1 last week" was answered
with Takeaway R2's 142 orders / $4,740.55).
"""

import logging

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .tools.backend import BackendFailure, get_json, restaurant_id

logger = logging.getLogger(__name__)

DATA_NAME = "Restaurant details"
SERVICE = "restaurant service"

_cache: dict[int, str] = {}


class _RestaurantName(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=150)


def configured_restaurant_name(client: httpx.Client | None = None) -> str | None:
    """The saved name, or None when the backend can't say. Only a success is cached,
    so a backend that starts after the agent is picked up on the next question."""
    try:
        scope = restaurant_id(DATA_NAME)
    except BackendFailure:
        return None
    if scope in _cache:
        return _cache[scope]
    try:
        record = _RestaurantName.model_validate(
            get_json(f"/restaurants/{scope}", data_name=DATA_NAME, service=SERVICE, client=client)
        )
    except (BackendFailure, ValidationError) as exc:
        logger.warning("Restaurant name unavailable (%s)", type(exc).__name__)
        return None
    _cache[scope] = record.name.strip()
    return _cache[scope]
