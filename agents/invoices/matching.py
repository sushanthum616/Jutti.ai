"""Which of the restaurant's ingredients an invoice line restocks.

Code first: a line matches an ingredient when every word of the ingredient's
name (without its bracketed note) is on the line, plurals allowed, and the most
specific name wins ("Wholemeal chapati flour" over "Plain flour"). That is
predictable and never guesses.

Lines code can't place ("Plain whole-milk yogurt" vs "Plain yoghurt", "Garam
masala" vs "Curry spice mix") go to the model in one text-only call. It may only
answer with a name from the restaurant's list or "none" (the JSON schema
enforces it), and the Approve card shows its picks as suggestions.
"""

import logging
import re
from collections.abc import Iterable
from typing import Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, create_model

from ..schemas.inventory import Ingredient
from ..tools.inventory_tools import stem

logger = logging.getLogger(__name__)

NO_INGREDIENT = "none"
SUGGEST_PROMPT = """You match supplier invoice lines to a restaurant's ingredient list.
For each line, pick the ingredient that line restocks, using a name exactly as listed.
Pick "none" when the line isn't one of the listed ingredients (packaging, cleaning
supplies, or a food the restaurant doesn't stock). Different names for the same
product count (yogurt = yoghurt, heavy cream = double cream); a different product
doesn't (chicken bones are not chicken breast)."""


def _words(text: str) -> set[str]:
    return {stem(word) for word in re.findall(r"[a-z]+", text.lower())}


def _core_words(name: str) -> set[str]:
    return _words(re.sub(r"\([^)]*\)", " ", name))


def code_match(description: str, ingredients: Iterable[Ingredient]) -> Ingredient | None:
    """The single most specific ingredient whose name words are all on the line, or None."""
    line_words = _words(description)
    found = [
        (len(core), ingredient)
        for ingredient in ingredients
        if ingredient.is_active and (core := _core_words(ingredient.name)) and core <= line_words
    ]
    if not found:
        return None
    best = max(size for size, _ in found)
    winners = [ingredient for size, ingredient in found if size == best]
    return winners[0] if len(winners) == 1 else None


def suggestion_schema(names: list[str]) -> type[BaseModel]:
    choice = Literal[tuple([*names, NO_INGREDIENT])]  # type: ignore[valid-type]
    pick = create_model("Pick", line=(int, ...), ingredient=(choice, ...))
    return create_model("Suggestions", picks=(list[pick], ...))


def validated_suggestions(
    picks: Iterable[dict], asked: set[int], by_name: dict[str, Ingredient]
) -> dict[int, Ingredient]:
    """Keep the first pick for each line we asked about that names a real ingredient."""
    result: dict[int, Ingredient] = {}
    for pick in picks:
        line, name = pick.get("line"), pick.get("ingredient")
        if line in asked and line not in result and name in by_name:
            result[line] = by_name[name]
    return result


def suggest_ingredients(
    model: BaseChatModel, lines: dict[int, str], ingredients: list[Ingredient]
) -> dict[int, Ingredient]:
    """Model suggestions for the lines code couldn't match. Optional: on any
    failure the lines simply stay unmatched for the manager."""
    active = [ingredient for ingredient in ingredients if ingredient.is_active]
    if not lines or not active:
        return {}
    by_name = {ingredient.name: ingredient for ingredient in active}
    listed = "\n".join(f"- {name}" for name in by_name)
    asked = "\n".join(f"{line}. {description}" for line, description in lines.items())
    structured = model.with_structured_output(suggestion_schema(list(by_name)), method="json_schema")
    try:
        result = structured.invoke([
            SystemMessage(SUGGEST_PROMPT),
            HumanMessage(f"Ingredients:\n{listed}\n\nInvoice lines:\n{asked}"),
        ])
    except Exception as exc:  # noqa: BLE001 - suggestions are optional
        logger.warning("Ingredient suggestions failed (%s)", type(exc).__name__)
        return {}
    picks = [pick.model_dump() for pick in getattr(result, "picks", [])]
    return validated_suggestions(picks, set(lines), by_name)
