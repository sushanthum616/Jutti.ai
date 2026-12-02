from decimal import Decimal

import pytest

from agents.invoices.matching import code_match, suggestion_schema, validated_suggestions
from agents.schemas.inventory import Ingredient

R2_NAMES = [
    "Basmati rice (dry)", "Butter", "Chicken breast (raw)", "Chopped tomatoes (tinned)",
    "Curry spice mix (ground spices)", "Desiccated coconut", "Double cream", "Fresh mint", "Garlic",
    "Ghee", "Ginger", "Gram flour (besan)", "Ground almonds", "Lamb mince (raw)",
    "Mango chutney (jarred)", "Mushrooms", "Onion", "Papadum (uncooked)", "Plain flour",
    "Plain yoghurt", "Potato", "Spinach", "Sugar", "Sultanas", "Vegetable oil",
    "Wholemeal chapati flour (atta)",
]
R2 = [
    Ingredient(id=i, restaurant_id=2, name=name, unit="grams", unit_cost=Decimal("0"), is_active=True)
    for i, name in enumerate(R2_NAMES, start=1)
]


def name_of(description: str) -> str | None:
    found = code_match(description, R2)
    return found.name if found else None


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("Basmati Rice Extra Long Grain", "Basmati rice (dry)"),
        ("Yellow onions", "Onion"),
        ("Russet potatoes", "Potato"),
        ("Atta Wholemeal Chapati Flour", "Wholemeal chapati flour (atta)"),
        ("All-purpose plain flour, unbleached, 50 lb bag", "Plain flour"),
        ("Gram Flour (Besan)", "Gram flour (besan)"),
        ("Heavy (double) cream, 1 qt", "Double cream"),
        ("Chicken breast, boneless skinless", "Chicken breast (raw)"),
        ("Chopped tomatoes in juice, #10 can, 6 cans per case", "Chopped tomatoes (tinned)"),
        ("Papadums, plain, 400 g", "Papadum (uncooked)"),
        ("Coconut desiccated 500g", "Desiccated coconut"),
        ("Button mushrooms", "Mushrooms"),
        ("Garlic, peeled", "Garlic"),
        ("Granulated cane sugar, extra fine", "Sugar"),
    ],
)
def test_code_matches_when_every_name_word_is_on_the_line(description, expected):
    assert name_of(description) == expected


@pytest.mark.parametrize(
    "description",
    [
        "Chicken bones for stock",  # chicken, but not breast
        "Takeout container 16 oz",
        "Plain whole-milk yogurt",  # yogurt vs yoghurt: left to the model
        "Garam masala blend",
        "Mint",  # "Fresh mint" needs both words
        "Ice",  # never a name inside a word: not "rice"
    ],
)
def test_code_leaves_unclear_lines_unmatched(description):
    assert name_of(description) is None


def test_the_most_specific_name_wins():
    flours = [i for i in R2 if "flour" in i.name.lower()]
    assert code_match("Wholemeal chapati flour, plain grind", flours).name == "Wholemeal chapati flour (atta)"


def test_a_tie_is_not_a_match():
    twins = [
        Ingredient(id=1, restaurant_id=2, name="Cream", unit="grams", unit_cost=Decimal("0"), is_active=True),
        Ingredient(id=2, restaurant_id=2, name="Cheese", unit="grams", unit_cost=Decimal("0"), is_active=True),
    ]
    assert code_match("Cream cheese", twins) is None


def test_suggestion_schema_only_allows_listed_names_or_none():
    schema = suggestion_schema(["Fresh mint", "Ghee"])
    choice = schema.model_json_schema()["$defs"]["Pick"]["properties"]["ingredient"]
    assert set(choice["enum"]) == {"Fresh mint", "Ghee", "none"}


def test_validated_suggestions_drop_unknown_lines_and_names():
    by_name = {i.name: i for i in R2}
    picks = [
        {"line": 1, "ingredient": "Fresh mint"},
        {"line": 2, "ingredient": "none"},
        {"line": 9, "ingredient": "Ghee"},  # not a line we asked about
        {"line": 3, "ingredient": "Saffron"},  # not an ingredient
        {"line": 1, "ingredient": "Ghee"},  # a second pick for the same line is ignored
    ]
    result = validated_suggestions(picks, asked={1, 2, 3}, by_name=by_name)
    assert {line: ingredient.name for line, ingredient in result.items()} == {1: "Fresh mint"}
