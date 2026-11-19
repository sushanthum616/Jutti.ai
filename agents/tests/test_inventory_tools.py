from decimal import Decimal

import httpx
import pytest

from agents.schemas.inventory import StockLevels
from agents.tools.inventory_tools import (
    MAX_INGREDIENT_QUERY_CHARS,
    MIN_INGREDIENT_QUERY_CHARS,
    get_stock_levels,
    matches_ingredient,
    stock_levels_for,
)

INGREDIENTS = [
    {"id": 1, "restaurant_id": 1, "name": "Rice", "unit": "grams", "unit_cost": "0.0040", "is_active": True},
    {"id": 2, "restaurant_id": 1, "name": "Chickpeas", "unit": "grams", "unit_cost": "0.0060", "is_active": True},
    {"id": 3, "restaurant_id": 1, "name": "Tomato", "unit": "grams", "unit_cost": "0.0050", "is_active": False},
    {"id": 4, "restaurant_id": 1, "name": "Basil", "unit": "grams", "unit_cost": "0.0300", "is_active": True},
]
BALANCES = [
    {"id": 1, "restaurant_id": 1, "ingredient_id": 1, "quantity_on_hand": "5000.0000",
     "updated_at": "2026-01-15T18:00:00Z"},
    {"id": 2, "restaurant_id": 1, "ingredient_id": 2, "quantity_on_hand": "0.0000",
     "updated_at": "2026-01-15T18:00:00Z"},
    {"id": 3, "restaurant_id": 1, "ingredient_id": 3, "quantity_on_hand": "2000.0000",
     "updated_at": "2026-01-15T18:00:00Z"},
]


def backend(ingredients=INGREDIENTS, balances=BALANCES, status=200, seen=None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request.url.path)
        if status != 200:
            return httpx.Response(status, json={"detail": "x"})
        if request.url.path.endswith("/ingredients"):
            return httpx.Response(200, json=ingredients)
        if request.url.path.endswith("/inventory"):
            return httpx.Response(200, json=balances)
        return httpx.Response(404, json={"detail": "Not Found"})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_all_stock_lists_names_units_and_quantities():
    result = stock_levels_for(client=backend())

    assert result["restaurant_id"] == 1
    assert result["ingredient_filter"] is None
    assert [(i["ingredient"], i["quantity_on_hand"], i["unit"]) for i in result["items"]] == [
        ("Rice", "5000", "grams"),
        ("Chickpeas", "0", "grams"),
        ("Tomato", "2000", "grams"),
    ]
    assert result["items"][2]["active"] is False


def test_quantities_drop_padding_zeros_but_keep_real_decimals():
    # The model copies raw fields, so "5000.0000" became "5,000.0000 grams" in answers.
    balances = [
        {**BALANCES[0], "quantity_on_hand": "2.5000"},
        {**BALANCES[1], "quantity_on_hand": "0.0040"},
        {**BALANCES[2], "quantity_on_hand": "1234567.8901"},
    ]

    result = stock_levels_for(client=backend(balances=balances))

    assert [i["quantity_on_hand"] for i in result["items"]] == ["2.5", "0.004", "1234567.8901"]


def test_cleaned_quantities_still_validate_as_stock_levels():
    result = stock_levels_for(client=backend())

    levels = StockLevels.model_validate(result)

    assert [item.quantity_on_hand for item in levels.items] == [Decimal("5000"), Decimal("0"), Decimal("2000")]


def test_ingredients_without_a_saved_balance_are_listed_separately_not_as_zero():
    result = stock_levels_for(client=backend())

    assert result["without_balance"] == ["Basil"]
    assert "Basil" not in [item["ingredient"] for item in result["items"]]


def test_reads_the_configured_restaurant(monkeypatch):
    monkeypatch.setenv("RESTROPILOT_RESTAURANT_ID", "7")
    monkeypatch.setenv("RESTROPILOT_API_BASE_URL", "http://backend.test/api/v1/")
    seen = []
    ingredients = [{**i, "restaurant_id": 7} for i in INGREDIENTS]
    balances = [{**b, "restaurant_id": 7} for b in BALANCES]

    stock_levels_for(client=backend(ingredients, balances, seen=seen))

    assert sorted(seen) == ["/api/v1/restaurants/7/ingredients", "/api/v1/restaurants/7/inventory"]


@pytest.mark.parametrize(
    "query, expected",
    [
        ("rice", ["Rice"]),
        ("RICE", ["Rice"]),
        ("  rice  ", ["Rice"]),
        ("tomatoes", ["Tomato"]),
        ("chickpea", ["Chickpeas"]),
    ],
)
def test_ingredient_filter_matches_forgivingly(query, expected):
    result = stock_levels_for(ingredient=query, client=backend())

    assert [item["ingredient"] for item in result["items"]] == expected
    assert result["ingredient_filter"] == query.strip()


def test_filter_applies_to_ingredients_without_balance_too():
    result = stock_levels_for(ingredient="basil", client=backend())

    assert result["items"] == []
    assert result["without_balance"] == ["Basil"]
    assert result["note"] is None


def test_unknown_ingredient_explains_it_is_not_recorded():
    result = stock_levels_for(ingredient="mozzarella", client=backend())

    assert result["items"] == [] and result["without_balance"] == []
    assert "mozzarella" in result["note"]
    assert "not recorded" in result["note"]


def test_blank_filter_means_all_ingredients():
    result = stock_levels_for(ingredient="   ", client=backend())

    assert result["ingredient_filter"] is None
    assert len(result["items"]) == 3


def test_restaurant_with_no_records_says_so():
    result = stock_levels_for(client=backend(ingredients=[], balances=[]))

    assert result["items"] == []
    assert "No ingredients" in result["note"]


def test_overlong_filter_is_an_invalid_request():
    result = stock_levels_for(ingredient="x" * (MAX_INGREDIENT_QUERY_CHARS + 1), client=backend())

    assert result["error"] == "invalid_request"


@pytest.mark.parametrize("status, phrase", [(404, "not found"), (500, "500"), (503, "503")])
def test_backend_errors_are_reported_unavailable(status, phrase):
    result = stock_levels_for(client=backend(status=status))

    assert result["error"] == "data_unavailable"
    assert result["detail"].startswith("Inventory data is unavailable")
    assert phrase in result["detail"]


def test_unreachable_backend_is_reported_unavailable():
    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    result = stock_levels_for(client=httpx.Client(transport=httpx.MockTransport(refuse)))

    assert result["error"] == "data_unavailable"
    assert "could not be reached" in result["detail"]


@pytest.mark.parametrize(
    "ingredients, balances",
    [
        ([{**INGREDIENTS[0], "unexpected": 1}], BALANCES[:1]),
        (INGREDIENTS, [{**BALANCES[0], "quantity_on_hand": "-1.0000"}]),
        ({"not": "a list"}, BALANCES),
    ],
)
def test_malformed_backend_data_is_reported_unavailable(ingredients, balances):
    result = stock_levels_for(client=backend(ingredients, balances))

    assert result["error"] == "data_unavailable"
    assert "malformed" in result["detail"]


@pytest.mark.parametrize(
    "ingredients, balances",
    [
        ([{**INGREDIENTS[0], "restaurant_id": 2}], BALANCES[:1]),
        (INGREDIENTS, [{**BALANCES[0], "restaurant_id": 2}]),
    ],
)
def test_data_for_another_restaurant_is_rejected(ingredients, balances):
    result = stock_levels_for(client=backend(ingredients, balances))

    assert result["error"] == "data_unavailable"
    assert "different restaurant" in result["detail"]


def test_balance_for_an_unknown_ingredient_is_rejected():
    orphan = {**BALANCES[0], "ingredient_id": 99}

    result = stock_levels_for(client=backend(INGREDIENTS, [orphan]))

    assert result["error"] == "data_unavailable"
    assert "unknown ingredient" in result["detail"]


def test_tool_schema_exposes_only_an_optional_ingredient():
    schema = get_stock_levels.args_schema.model_json_schema()

    assert set(schema["properties"]) == {"ingredient"}
    assert schema.get("required", []) == []
    assert "rice" in schema["properties"]["ingredient"]["description"]



@pytest.mark.parametrize(
    "query, name",
    [("rice", "Rice"), ("tomatoes", "Tomato"), ("chickpea", "Chickpeas"), ("potatoes", "Potato"),
     ("mozz", "Mozzarella"), ("sauces", "Tomato sauce"), ("tomato", "Cherry tomatoes")],
)
def test_matches_ingredient_accepts_plurals_and_partial_names(query, name):
    assert matches_ingredient(query, name)


@pytest.mark.parametrize(
    "query, name",
    [("rice", "Ice"), ("steak", "Tea"), ("boil", "Oil"), ("ham", "Graham flour"), ("rice", "   "), ("rice", "")],
)
def test_matches_ingredient_rejects_names_merely_inside_the_query(query, name):
    assert not matches_ingredient(query, name)


def test_exact_name_wins_over_partial_matches():
    ingredients = [*INGREDIENTS, {"id": 5, "restaurant_id": 1, "name": "Rice flour", "unit": "grams",
                                  "unit_cost": "0.0100", "is_active": True}]

    result = stock_levels_for(ingredient="rice", client=backend(ingredients, BALANCES))

    assert [item["ingredient"] for item in result["items"]] == ["Rice"]


def test_exact_match_wins_even_when_another_name_contains_it():
    ingredients = [*INGREDIENTS, {"id": 5, "restaurant_id": 1, "name": "Cherry tomato", "unit": "grams",
                                  "unit_cost": "0.0100", "is_active": True}]

    result = stock_levels_for(ingredient="tomatoes", client=backend(ingredients, BALANCES))

    assert [item["ingredient"] for item in result["items"]] == ["Tomato"]


def test_a_query_matching_several_ingredients_returns_all_of_them():
    ingredients = [*INGREDIENTS, {"id": 5, "restaurant_id": 1, "name": "Cherry tomato", "unit": "grams",
                                  "unit_cost": "0.0100", "is_active": True}]
    balances = [*BALANCES, {"id": 5, "restaurant_id": 1, "ingredient_id": 5, "quantity_on_hand": "10.0000",
                            "updated_at": "2026-01-15T18:00:00Z"}]

    result = stock_levels_for(ingredient="tom", client=backend(ingredients, balances))

    assert [item["ingredient"] for item in result["items"]] == ["Tomato", "Cherry tomato"]


def test_too_short_filter_is_an_invalid_request():
    result = stock_levels_for(ingredient="a" * (MIN_INGREDIENT_QUERY_CHARS - 1), client=backend())

    assert result["error"] == "invalid_request"


def test_duplicate_ingredient_names_are_flagged():
    duplicate = {"id": 5, "restaurant_id": 1, "name": "Rice", "unit": "kg", "unit_cost": "4.0000", "is_active": False}
    balances = [*BALANCES, {"id": 5, "restaurant_id": 1, "ingredient_id": 5, "quantity_on_hand": "3.0000",
                            "updated_at": "2026-01-15T18:00:00Z"}]

    result = stock_levels_for(ingredient="rice", client=backend([*INGREDIENTS, duplicate], balances))

    assert [(i["ingredient"], i["unit"]) for i in result["items"]] == [("Rice", "grams"), ("Rice", "kg")]
    assert "Rice" in result["note"] and "more than one" in result["note"].lower()


def test_inactive_ingredient_found_by_filter_is_marked_inactive():
    result = stock_levels_for(ingredient="tomato", client=backend())

    assert result["items"][0]["active"] is False


def test_failure_on_the_second_read_is_reported_unavailable():
    def handler(request):
        if request.url.path.endswith("/ingredients"):
            return httpx.Response(200, json=INGREDIENTS)
        return httpx.Response(500, json={"detail": "x"})

    result = stock_levels_for(client=httpx.Client(transport=httpx.MockTransport(handler)))

    assert result["error"] == "data_unavailable"
    assert "500" in result["detail"]


def test_non_json_body_is_reported_malformed():
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, text="<html>")))

    result = stock_levels_for(client=client)

    assert result["error"] == "data_unavailable"
    assert "malformed" in result["detail"]


def test_invalid_restaurant_config_is_reported(monkeypatch):
    monkeypatch.setenv("RESTROPILOT_RESTAURANT_ID", "abc")

    result = stock_levels_for(client=backend())

    assert result["error"] == "data_unavailable"
    assert "configuration" in result["detail"]


def test_invalid_base_url_config_is_reported(monkeypatch):
    monkeypatch.setenv("RESTROPILOT_API_BASE_URL", "http://[::1/api/v1")

    result = stock_levels_for()

    assert result["error"] == "data_unavailable"
    assert "configuration" in result["detail"]


def test_summary_states_every_listed_fact_in_plain_words():
    result = stock_levels_for(client=backend())

    assert result["summary"] == (
        "Rice: 5,000 grams; Chickpeas: 0 grams; Tomato: 2,000 grams (inactive); Basil: no saved balance."
    )


def test_summary_carries_the_note_when_nothing_matches():
    result = stock_levels_for(ingredient="mozzarella", client=backend())

    assert result["summary"] == result["note"]
