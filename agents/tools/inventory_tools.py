import logging

import httpx
from langchain_core.tools import tool
from pydantic import TypeAdapter, ValidationError

from ..formatting import format_quantity
from ..schemas.inventory import Ingredient, InventoryBalance, StockItem, StockLevels
from .backend import BackendFailure, get_json, invalid_request, restaurant_id, unavailable

logger = logging.getLogger(__name__)

DATA_NAME = "Inventory data"
SERVICE = "inventory service"
# Ingredient names are at most 150 characters in the backend. One-letter
# queries would match nearly every ingredient.
MIN_INGREDIENT_QUERY_CHARS = 2
MAX_INGREDIENT_QUERY_CHARS = 150

_INGREDIENTS = TypeAdapter(list[Ingredient])
_BALANCES = TypeAdapter(list[InventoryBalance])


def _stem(text: str) -> str:
    """Casefolded, trimmed, and roughly singular: "Tomatoes" -> "tomato", "Chickpeas" -> "chickpea"."""
    text = " ".join(text.casefold().split())
    if text.endswith("es") and len(text) > 3:
        return text[:-2]
    if text.endswith("s") and len(text) > 2:
        return text[:-1]
    return text


def matches_ingredient(query: str, name: str) -> bool:
    """The query names this ingredient, allowing plurals and partial names.

    The query must start at a word of the name ("mozz" finds "Mozzarella",
    "tomato" finds "Cherry tomato"), so "ham" doesn't find "Graham flour". A
    name is never matched for being inside the query, so "rice" doesn't find
    "Ice" and "boil" doesn't find "Oil".
    """
    query_stem, name_stem = _stem(query), _stem(name)
    return bool(query_stem) and bool(name_stem) and f" {query_stem}" in f" {name_stem}"


def matching_ingredients(query: str | None, ingredients: list[Ingredient]) -> list[Ingredient]:
    if query is None:
        return ingredients
    exact = [i for i in ingredients if _stem(i.name) == _stem(query)]
    # An exact name wins: "rice" means Rice, not Rice flour too.
    return exact or [i for i in ingredients if matches_ingredient(query, i.name)]


def _malformed(data_name: str, exc: ValidationError) -> BackendFailure:
    logger.warning("Inventory response was malformed (%s)", type(exc).__name__)
    return BackendFailure(unavailable(data_name, f"the {SERVICE} returned malformed data"))


def fetch_ingredients(scope: int, client: httpx.Client | None, data_name: str = DATA_NAME) -> list[Ingredient]:
    """The restaurant's ingredients, validated. Raises BackendFailure with the result to return."""
    body = get_json(f"/restaurants/{scope}/ingredients", data_name=data_name, service=SERVICE, client=client)
    try:
        ingredients = _INGREDIENTS.validate_python(body)
    except ValidationError as exc:
        raise _malformed(data_name, exc) from None
    if any(ingredient.restaurant_id != scope for ingredient in ingredients):
        logger.warning("Ingredients response did not match the configured restaurant")
        raise BackendFailure(
            unavailable(data_name, f"the {SERVICE} returned data for a different restaurant")
        )
    return ingredients


def _fetch(scope: int, client: httpx.Client | None) -> tuple[list[Ingredient], list[InventoryBalance]]:
    """Both reads, validated. Raises BackendFailure with the result to return."""
    ingredients = fetch_ingredients(scope, client)
    balances_body = get_json(
        f"/restaurants/{scope}/inventory", data_name=DATA_NAME, service=SERVICE, client=client
    )
    try:
        balances = _BALANCES.validate_python(balances_body)
    except ValidationError as exc:
        raise _malformed(DATA_NAME, exc) from None

    if any(record.restaurant_id != scope for record in balances):
        logger.warning("Inventory response did not match the configured restaurant")
        raise BackendFailure(
            unavailable(DATA_NAME, f"the {SERVICE} returned data for a different restaurant")
        )
    known = {ingredient.id for ingredient in ingredients}
    if any(balance.ingredient_id not in known for balance in balances):
        # The two reads are separate requests; an ingredient added in between
        # would leave a balance we can't name. Never report it under a guess.
        logger.warning("Inventory balances referenced unknown ingredients")
        raise BackendFailure(
            unavailable(DATA_NAME, f"the {SERVICE} returned balances for unknown ingredients")
        )
    return ingredients, balances


def _note(query: str | None, ingredients: list[Ingredient], matched: list[Ingredient]) -> str | None:
    if not ingredients:
        return "No ingredients are recorded for this restaurant."
    if query and not matched:
        return f"No ingredient matching '{query}' is recorded for this restaurant, so its stock is not recorded."
    names = [_stem(i.name) for i in matched]
    duplicates = sorted({i.name for i in matched if names.count(_stem(i.name)) > 1})
    if duplicates:
        # The backend allows repeated names; say so rather than let them look like one item.
        return (
            f"More than one ingredient is named {', '.join(duplicates)}; each is listed "
            "separately with its own unit and status."
        )
    return None


def _summary(items: list[StockItem], without_balance: list[str], note: str | None) -> str:
    facts = [
        f"{item.ingredient}: {format_quantity(item.quantity_on_hand)} {item.unit}"
        + ("" if item.active else " (inactive)")
        for item in items
    ]
    facts += [f"{name}: no saved balance" for name in without_balance]
    sentence = "; ".join(facts) + "." if facts else ""
    return " ".join(part for part in (sentence, note or "") if part)


def stock_levels_for(ingredient: str | None = None, client: httpx.Client | None = None) -> dict:
    query = (ingredient or "").strip() or None
    if query and not MIN_INGREDIENT_QUERY_CHARS <= len(query) <= MAX_INGREDIENT_QUERY_CHARS:
        return invalid_request(
            f"ingredient must be {MIN_INGREDIENT_QUERY_CHARS} to {MAX_INGREDIENT_QUERY_CHARS} "
            "characters; use an ingredient name like rice, or leave it out for all ingredients."
        )

    try:
        scope = restaurant_id(DATA_NAME)
        ingredients, balances = _fetch(scope, client)
    except BackendFailure as failure:
        return failure.result

    matched = matching_ingredients(query, ingredients)
    matched_by_id = {i.id: i for i in matched}
    items = [
        StockItem(
            ingredient=matched_by_id[b.ingredient_id].name,
            unit=matched_by_id[b.ingredient_id].unit,
            quantity_on_hand=b.quantity_on_hand,
            updated_at=b.updated_at,
            active=matched_by_id[b.ingredient_id].is_active,
        )
        for b in balances
        if b.ingredient_id in matched_by_id
    ]
    with_balance = {b.ingredient_id for b in balances}
    without_balance = [i.name for i in matched if i.id not in with_balance]
    note = _note(query, ingredients, matched)
    levels = StockLevels(
        restaurant_id=scope,
        ingredient_filter=query,
        items=items,
        without_balance=without_balance,
        note=note,
        summary=_summary(items, without_balance, note),
    )
    return levels.model_dump(mode="json")


@tool(parse_docstring=True)
def get_stock_levels(ingredient: str | None = None) -> dict:
    """Get how much of each ingredient the restaurant has in stock right now.

    Use this for inventory questions, such as how much rice is left or what the
    current stock levels are.

    Args:
        ingredient: An ingredient name to look up, such as "rice". Leave it out to get every ingredient.
    """
    return stock_levels_for(ingredient=ingredient)
