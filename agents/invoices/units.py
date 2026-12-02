"""Turn an invoice line's quantity and unit into grams, in code, never by the model.

Weights convert exactly (1 lb = 453.59237 g by definition), including pack
sizes printed in the unit or the description: "bag 10 kg", "case (6 x 1 kg)",
"Basmati rice, 20 kg bag". Volumes and counts can't become grams without a
density or a piece weight, so they return no grams and a reason; the manager
types the weight on the Approve card.
"""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

GRAMS_PER = {
    "g": Decimal("1"), "gr": Decimal("1"), "gram": Decimal("1"), "grams": Decimal("1"),
    "kg": Decimal("1000"), "kgs": Decimal("1000"), "kilo": Decimal("1000"), "kilos": Decimal("1000"),
    "kilogram": Decimal("1000"), "kilograms": Decimal("1000"),
    "lb": Decimal("453.59237"), "lbs": Decimal("453.59237"),
    "pound": Decimal("453.59237"), "pounds": Decimal("453.59237"),
    "oz": Decimal("28.349523125"), "ounce": Decimal("28.349523125"), "ounces": Decimal("28.349523125"),
}
VOLUME_UNITS = (
    "l", "ltr", "litre", "litres", "liter", "liters", "ml", "qt", "quart", "quarts",
    "gal", "gallon", "gallons", "pt", "pint", "pints", "floz",
)
# The backend stores quantities with four decimal places.
GRAM_PLACES = Decimal("0.0001")

_NUMBER = r"(\d+(?:\.\d+)?)"
_WEIGHT = "|".join(sorted(GRAMS_PER, key=len, reverse=True))
_VOLUME = "|".join(sorted(VOLUME_UNITS, key=len, reverse=True))
_PACK_OF_PACKS = re.compile(rf"{_NUMBER}\s*[x×]\s*{_NUMBER}\s*({_WEIGHT})\b", re.IGNORECASE)
_PACK = re.compile(rf"{_NUMBER}\s*({_WEIGHT})\b", re.IGNORECASE)
_SIZED_VOLUME = re.compile(rf"{_NUMBER}\s*({_VOLUME})\b", re.IGNORECASE)


@dataclass(frozen=True)
class Conversion:
    grams: Decimal | None
    text: str  # how the grams were worked out, or why they couldn't be


def _plain(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _grams_text(value: Decimal) -> str:
    return f"{format(value.normalize(), ',f')} g"


def _rounded(value: Decimal) -> Decimal:
    return value.quantize(GRAM_PLACES, rounding=ROUND_HALF_UP)


def _pack_grams(text: str) -> tuple[Decimal, str] | None:
    """Grams in one pack named in the text, and how it was written, if any."""
    if match := _PACK_OF_PACKS.search(text):
        count, size, unit = Decimal(match[1]), Decimal(match[2]), match[3].lower()
        return count * size * GRAMS_PER[unit], f"({_plain(count)} × {_plain(size)} {unit})"
    if match := _PACK.search(text):
        size, unit = Decimal(match[1]), match[2].lower()
        return size * GRAMS_PER[unit], f"{_plain(size)} {unit}"
    return None


def _volume(text: str, unit_word: str) -> str | None:
    if match := _SIZED_VOLUME.search(text):
        return f"{_plain(Decimal(match[1]))} {match[2]}"
    return unit_word if unit_word in VOLUME_UNITS else None


def to_grams(quantity: Decimal, unit: str, description: str) -> Conversion:
    if quantity <= 0:
        return Conversion(None, "The quantity must be more than zero; enter the grams.")
    unit_word = re.sub(r"[^a-z]", "", unit.lower())

    if unit_word in GRAMS_PER:
        grams = _rounded(quantity * GRAMS_PER[unit_word])
        if unit_word in {"g", "gr", "gram", "grams"}:
            return Conversion(grams, _grams_text(grams))
        return Conversion(grams, f"{_plain(quantity)} {unit.strip().lower()} = {_grams_text(grams)}")

    for text in (unit, description):
        if pack := _pack_grams(text):
            pack_grams, written = pack
            grams = _rounded(quantity * pack_grams)
            return Conversion(grams, f"{_plain(quantity)} × {written} = {_grams_text(grams)}")
        if volume := _volume(text, unit_word if text is unit else ""):
            return Conversion(None, f"Volume ({volume}) can't be converted to grams; enter the weight.")

    shown = unit.strip() or "no unit"
    return Conversion(None, f"'{shown}' isn't a weight; enter the grams.")
