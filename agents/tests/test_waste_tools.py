import copy

import httpx
import pytest

from agents.tools.waste_tools import get_ingredient_waste, waste_report_for

INGREDIENTS = [
    {"id": 1, "restaurant_id": 1, "name": "Rice", "unit": "grams", "unit_cost": "0.0040", "is_active": True},
    {"id": 3, "restaurant_id": 1, "name": "Tomato", "unit": "grams", "unit_cost": "0.0050", "is_active": False},
]

# The seed's state: a saved balance but no stock ledger.
NO_LEDGER = {
    "restaurant_id": 1,
    "ingredient_id": 1,
    "name": "Rice",
    "unit": "grams",
    "is_active": True,
    "start_date": "2026-01-01",
    "end_date": "2026-01-31",
    "timezone": "America/Los_Angeles",
    "calculation_basis": "recorded_gross_waste_before_corrections",
    "gross_recorded_waste_quantity": None,
    "qualifying_waste_operation_count": 0,
    "reversed_qualifying_waste_count": 0,
    "coverage": "ledger_unavailable",
    "opening_recorded_at": None,
    "reconciliation": {
        "status": "uninitialized",
        "quantity_on_hand": "5000.0000",
        "stock_updated_at": "2026-01-15T18:00:00Z",
        "ledger_quantity": None,
        "difference": None,
        "movement_count": 0,
        "opening_operation_id": None,
    },
}

# The contract's arithmetic example: originals 125.2500 + 10.0000, the first reversed later.
RECORDED = {
    **NO_LEDGER,
    "gross_recorded_waste_quantity": "135.2500",
    "qualifying_waste_operation_count": 2,
    "reversed_qualifying_waste_count": 1,
    "coverage": "recorded_entries_only",
    "opening_recorded_at": "2026-01-01T08:00:00Z",
    "reconciliation": {
        "status": "reconciled",
        "quantity_on_hand": "4989.9900",
        "stock_updated_at": "2026-01-20T18:00:00Z",
        "ledger_quantity": "4989.9900",
        "difference": "0.0000",
        "movement_count": 5,
        "opening_operation_id": 10,
    },
}


def with_changes(report: dict, reconciliation: dict | None = None, **fields) -> dict:
    changed = copy.deepcopy(report)
    changed.update(fields)
    changed["reconciliation"].update(reconciliation or {})
    return changed


NO_WASTE = with_changes(
    RECORDED, gross_recorded_waste_quantity="0.0000", qualifying_waste_operation_count=0,
    reversed_qualifying_waste_count=0,
)
DISCREPANCY = with_changes(
    RECORDED,
    reconciliation={"status": "discrepancy", "quantity_on_hand": "5000.0000", "difference": "10.0100"},
)


def backend(report=RECORDED, ingredients=INGREDIENTS, waste_status=200, waste_body=None, seen=None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append((request.url.path, dict(request.url.params)))
        if request.url.path.endswith("/ingredients"):
            return httpx.Response(200, json=ingredients)
        if request.url.path.endswith("/inventory/waste"):
            return httpx.Response(waste_status, json=report if waste_body is None else waste_body)
        return httpx.Response(404, json={"detail": "Not Found"})

    return httpx.Client(transport=httpx.MockTransport(handler))


def waste(report=RECORDED, ingredient="rice", first_day="2026-01-01", last_day="2026-01-31", **kwargs) -> dict:
    return waste_report_for(ingredient, first_day, last_day, client=backend(report, **kwargs))


# --- Reports ----------------------------------------------------------------


def test_recorded_waste_keeps_exact_figures_and_says_before_corrections():
    result = waste()

    assert result["gross_recorded_waste_quantity"] == "135.2500"
    assert result["summary"] == (
        "Rice: 135.25 grams gross recorded waste (before corrections) from 2 original waste "
        "entries recorded Jan 1 – Jan 31, 2026; 1 of those entries was reversed in current "
        "records. Saved stock matches the stock ledger."
    )


def test_ledger_unavailable_is_never_reported_as_zero():
    result = waste(NO_LEDGER)

    assert result["gross_recorded_waste_quantity"] is None
    assert result["summary"] == (
        "Rice: waste can't be reported for Jan 1 – Jan 31, 2026 because no stock ledger is "
        "recorded for this ingredient (it has a saved balance of 5,000 grams, but no stock "
        "movements)."
    )


def test_unknown_stock_says_nothing_is_recorded():
    report = with_changes(NO_LEDGER, reconciliation={
        "status": "unknown_stock", "quantity_on_hand": None, "stock_updated_at": None})

    assert waste(report)["summary"].endswith("(no saved balance or stock movements are recorded).")


def test_initialized_ledger_with_no_waste_is_a_real_zero():
    result = waste(NO_WASTE)

    assert result["summary"].startswith(
        "Rice: no original waste entries were recorded Jan 1 – Jan 31, 2026 (gross recorded waste 0 grams)."
    )


def test_discrepancy_is_a_warning_and_the_report_still_stands():
    result = waste(DISCREPANCY)

    assert result["gross_recorded_waste_quantity"] == "135.2500"
    assert result["summary"].endswith(
        "Warning: saved stock (5,000 grams) differs from the stock ledger (4,989.99 grams) by 10.01 grams."
    )


def test_inactive_ingredient_is_labeled():
    report = with_changes(RECORDED, ingredient_id=3, name="Tomato", is_active=False)

    assert waste(report, ingredient="tomatoes")["summary"].startswith("Tomato (inactive): 135.25 grams")


# --- Scope and requests -----------------------------------------------------


def test_reads_the_configured_restaurant_and_the_matched_ingredient(monkeypatch):
    monkeypatch.setenv("RESTROPILOT_RESTAURANT_ID", "7")
    monkeypatch.setenv("RESTROPILOT_API_BASE_URL", "http://backend.test/api/v1/")
    seen = []
    ingredients = [{**i, "restaurant_id": 7} for i in INGREDIENTS]
    report = with_changes(RECORDED, restaurant_id=7, ingredient_id=3, name="Tomato", is_active=False)

    waste(report, ingredient="tomatoes", ingredients=ingredients, seen=seen)

    assert seen == [
        ("/api/v1/restaurants/7/ingredients", {}),
        ("/api/v1/restaurants/7/ingredients/3/inventory/waste",
         {"start_date": "2026-01-01", "end_date": "2026-01-31"}),
    ]


def test_unknown_ingredient_never_reaches_the_waste_read():
    seen = []

    result = waste(ingredient="saffron", seen=seen)

    assert result == {
        "error": "data_unavailable",
        "detail": "Waste data is unavailable: no ingredient matching 'saffron' is recorded for this restaurant.",
    }
    assert [path for path, _ in seen] == ["/api/v1/restaurants/1/ingredients"]


@pytest.mark.parametrize(
    "ingredients, names",
    [
        ([{**INGREDIENTS[0], "id": 5, "name": "Cherry tomato"}, {**INGREDIENTS[0], "id": 6, "name": "Tomato paste"}],
         "Cherry tomato, Tomato paste"),
        ([INGREDIENTS[0], {**INGREDIENTS[0], "id": 2}], "Rice, Rice"),
    ],
)
def test_ambiguous_ingredient_is_never_guessed(ingredients, names):
    query = "tomato" if "tomato" in names.casefold() else "rice"
    seen = []

    result = waste(ingredient=query, ingredients=ingredients, seen=seen)

    assert result["error"] == "data_unavailable"
    assert result["detail"] == (
        f"Waste data is unavailable: more than one ingredient matches '{query}' ({names}); "
        "ask the user which one they mean."
    )
    assert len(seen) == 1


@pytest.mark.parametrize("ingredient", ["", "  ", "x", "x" * 151])
def test_ingredient_name_length_is_checked(ingredient):
    assert waste(ingredient=ingredient)["error"] == "invalid_request"


@pytest.mark.parametrize("first_day, last_day", [("2026-01-01", None), (None, "2026-01-31"), (None, None)])
def test_both_dates_are_required(first_day, last_day):
    assert waste(first_day=first_day, last_day=last_day)["error"] == "invalid_request"


# --- Backend failures -------------------------------------------------------


def test_ingredient_404_is_explained_without_blaming_the_restaurant():
    result = waste(waste_status=404, waste_body={"detail": "Ingredient not found."})

    assert result["detail"] == (
        "Waste data is unavailable: that ingredient was not found for this restaurant."
    )


def test_other_404_is_generic():
    result = waste(waste_status=404, waste_body={"detail": "Not Found"})

    assert result["detail"] == "Waste data is unavailable: the inventory service returned HTTP 404."


def test_rejected_dates_are_an_invalid_request():
    result = waste(waste_status=422, waste_body={"detail": []})

    assert result["error"] == "invalid_request"
    assert "YYYY-MM-DD" in result["detail"]


@pytest.mark.parametrize("status", [500, 503])
def test_server_errors_are_unavailable(status):
    result = waste(waste_status=status, waste_body={"detail": "Unable to read recorded inventory waste."})

    assert result["error"] == "data_unavailable"
    assert str(status) in result["detail"]


def test_unreachable_backend_is_unavailable():
    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    client = httpx.Client(transport=httpx.MockTransport(refuse))

    result = waste_report_for("rice", "2026-01-01", "2026-01-31", client=client)

    assert result["error"] == "data_unavailable"
    assert "could not be reached" in result["detail"]


@pytest.mark.parametrize(
    "report",
    [
        with_changes(RECORDED, gross_recorded_waste_quantity=135.25),  # a JSON number, not exact text
        with_changes(RECORDED, gross_recorded_waste_quantity="135.25"),  # not four places
        with_changes(RECORDED, gross_recorded_waste_quantity="-1.0000"),  # gross is never negative
        with_changes(RECORDED, unexpected=1),
        with_changes(RECORDED, calculation_basis="net_waste"),
        with_changes(RECORDED, reversed_qualifying_waste_count=3),  # more reversed than originals
        with_changes(NO_LEDGER, gross_recorded_waste_quantity="0.0000"),  # no ledger, yet a figure
        with_changes(RECORDED, coverage="ledger_unavailable"),
        with_changes(NO_WASTE, qualifying_waste_operation_count=1),  # zero gross with an entry
        with_changes(NO_LEDGER, reconciliation={"ledger_quantity": "1.0000"}),
        with_changes(RECORDED, reconciliation={"difference": "1.0000"}),  # "reconciled" yet differs
        with_changes(DISCREPANCY, reconciliation={"difference": "5.0000"}),  # not saved minus ledger
        with_changes(RECORDED, opening_recorded_at="2026-01-01T08:00:00"),  # no timezone
        with_changes(RECORDED, qualifying_waste_operation_count=True),
        with_changes(RECORDED, start_date=20260101),
    ],
)
def test_malformed_reports_are_unavailable(report):
    result = waste(report)

    assert result["error"] == "data_unavailable"
    assert "malformed" in result["detail"]


@pytest.mark.parametrize(
    "fields",
    [{"restaurant_id": 2}, {"ingredient_id": 3}, {"start_date": "2026-01-02"}, {"end_date": "2026-02-01"}],
)
def test_report_for_a_different_request_is_rejected(fields):
    result = waste(with_changes(RECORDED, **fields))

    assert result["error"] == "data_unavailable"
    assert "different request" in result["detail"]


def test_tool_asks_for_an_ingredient_and_explicit_dates():
    assert set(get_ingredient_waste.args) == {"ingredient", "first_day", "last_day"}
