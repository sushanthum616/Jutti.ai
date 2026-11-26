"""The routing eval asks about ingredients the demo restaurant actually stocks.

The agent runs against Takeaway R2 (the replayed takeaway history, #183). Questions
about ingredients it doesn't have (mozzarella, basil...) test the right tool choice
but not a realistic request, and the live answer would be "not recorded". The
names come from the committed demo tables, so this needs no database.
"""

import csv
from pathlib import Path

from agents.evals.routing_eval import ALL_INGREDIENTS, CASES

DEMO = Path(__file__).resolve().parents[2] / "data" / "demo"
RESTAURANT_KEY = "takeaway_r2"


def r2_ingredient_names() -> set[str]:
    with (DEMO / "stock-snapshot-v1" / "stock_on_hand.csv").open(newline="") as f:
        stocked = {row["ingredient_key"] for row in csv.DictReader(f) if row["restaurant_key"] == RESTAURANT_KEY}
    with (DEMO / "recipe-table-v1" / "ingredients.csv").open(newline="") as f:
        return {row["name"] for row in csv.DictReader(f) if row["ingredient_key"] in stocked}


def test_the_demo_tables_list_r2_ingredients():
    names = r2_ingredient_names()

    assert "Basmati rice (dry)" in names
    assert len(names) > 20


def test_every_graded_ingredient_is_one_r2_stocks():
    names = r2_ingredient_names()
    asked = {c.expected_ingredient for c in CASES} - {None, ALL_INGREDIENTS}

    assert asked, "the eval should grade some ingredient arguments"
    assert asked <= names, f"not stocked by {RESTAURANT_KEY}: {sorted(asked - names)}"
