"""Boundary and reconciliation checks using invented fixtures, not source data."""

import csv
import hashlib
import json
from zipfile import ZipFile

import pytest

from ml.src.data.clean_takeaway import clean_dataset


def save(path, fields, rows):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)


def read(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.fixture
def source(tmp_path):
    folder = tmp_path / "source"
    folder.mkdir()
    for rid, label in [(1, "Order Number"), (2, "Order ID")]:
        save(
            folder / f"restaurant-{rid}-orders.csv",
            [
                label,
                "Order Date",
                "Item Name",
                "Quantity",
                "Product Price",
                "Total products",
            ],
            [
                ["10", "02/01/2019 18:30", "Example Dish", "2", "1.25", "2"],
                ["10", "02/01/2019 18:30", "Example Dish", "2", "1.25", "2"],
                ["11", "04/01/2019 18:00", "example dish", "1", "1.50", "1"],
            ],
        )
        save(
            folder / f"restaurant-{rid}-products-price.csv",
            ["Item Name", "Product Price"],
            [
                ["Example Dish", "2.00"],
                ["Catalog Only", "3.00"],
            ],
        )
    return folder


def test_preserves_all_lines_prices_and_restaurant_scopes(source, tmp_path):
    output = tmp_path / "out"
    original = {p.name: p.read_bytes() for p in source.iterdir()}
    result = clean_dataset(source, output)
    rows = read(output / "restaurant_orders_clean.csv")
    assert result["order_rows_preserved"] == 6
    assert len({r["source_line_key"] for r in rows}) == 6
    assert len({r["order_key"] for r in rows}) == 4
    assert len({r["menu_item_key"] for r in rows}) == 2
    assert {r["catalog_unit_price"] for r in rows} == {"2.00"}
    assert sum(float(r["line_amount"]) for r in rows) == 13
    assert sum(int(r["quantity"]) for r in rows) == 10
    assert rows[0]["order_date"] == "2019-01-02"
    assert rows[0]["raw_order_date"] == "02/01/2019 18:30"
    assert rows[0]["raw_order_number"] == "10"
    assert rows[0]["raw_order_id"] == ""
    assert rows[-1]["raw_order_id"] == "11"
    assert rows[-1]["raw_item_name"] == "example dish"
    assert rows[-1]["item_name"] == "Example Dish"
    assert sum(int(r["exact_duplicate_occurrence"]) > 1 for r in rows) == 2
    assert all(
        "exact_duplicate_candidate" in r["quality_flags"]
        for r in rows
        if r["source_order_id"] == "10"
    )
    products = read(output / "restaurant_products_clean.csv")
    assert len(products) == 4
    assert sum(r["order_line_count"] == "0" for r in products) == 2
    assert original == {p.name: p.read_bytes() for p in source.iterdir()}


def test_no_missing_date_zero_imputation_and_no_training_ready_claim(source, tmp_path):
    output = tmp_path / "out"
    result = clean_dataset(source, output)
    daily = read(output / "daily_item_sales_observed.csv")
    assert len(daily) == 4
    assert "2019-01-03" not in {r["date"] for r in daily}
    assert sum(int(r["quantity_observed"]) for r in daily) == 10
    calendar = read(output / "restaurant_date_coverage.csv")
    missing = [r for r in calendar if r["date"] == "2019-01-03"]
    assert len(missing) == 2
    assert all(r["record_status"] == "no_records_unknown" for r in missing)
    assert not result["ready_for_existing_completed_daily_sales_training_contract"]


def test_ambiguous_catalog_rejected_before_join_fanout(source, tmp_path):
    path = source / "restaurant-1-products-price.csv"
    with path.open("a") as stream:
        stream.write("example dish,4.00\n")
    with pytest.raises(ValueError, match="Ambiguous"):
        clean_dataset(source, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_invalid_and_unmatched_order_preserved_without_price_or_quantity_invention(
    source, tmp_path
):
    with (source / "restaurant-1-orders.csv").open("a") as stream:
        stream.write("12,31/02/2019 12:00,Unlisted Variant,-1,NaN,1\n")
    result = clean_dataset(source, tmp_path / "out")
    rows = read(tmp_path / "out/restaurant_orders_clean.csv")
    row = next(r for r in rows if r["raw_item_name"] == "Unlisted Variant")
    assert result["order_rows_preserved"] == 7
    assert row["quantity"] == row["line_amount"] == row["order_date"] == ""
    assert row["catalog_match_status"] == "unmatched"
    assert row["raw_quantity"] == "-1"
    assert "invalid_order_date" in row["quality_flags"]
    assert "invalid_order_price" in row["quality_flags"]


def test_punctuation_variants_are_not_fuzzy_merged(source, tmp_path):
    with (source / "restaurant-1-orders.csv").open("a") as stream:
        stream.write("12,04/01/2019 19:00,Example-Dish,1,2.00,1\n")
    clean_dataset(source, tmp_path / "out")
    rows = read(tmp_path / "out/restaurant_orders_clean.csv")
    row = next(r for r in rows if r["raw_item_name"] == "Example-Dish")
    assert row["catalog_match_status"] == "unmatched"
    assert row["menu_item_key"] != rows[0]["menu_item_key"]


def test_reproducible_csv_checksums_zip_and_no_overwrite(source, tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    clean_dataset(source, first)
    clean_dataset(source, second)
    for path in first.glob("*.csv"):
        assert path.read_bytes() == (second / path.name).read_bytes()
    for line in (first / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        assert hashlib.sha256((first / name).read_bytes()).hexdigest() == digest
    with ZipFile(first / "clean_takeaway_dataset.zip") as archive:
        assert archive.testzip() is None
        assert (
            archive.read("restaurant_orders_clean.csv")
            == (first / "restaurant_orders_clean.csv").read_bytes()
        )
    assert json.loads((first / "manifest.json").read_text())["timezone"] is None
    with pytest.raises(FileExistsError):
        clean_dataset(source, first)


def test_unexpected_columns_fail_instead_of_losing_data(source, tmp_path):
    path = source / "restaurant-1-products-price.csv"
    path.write_text("Item Name,Product Price,extra\nExample Dish,2.00,keep me\n")
    with pytest.raises(ValueError, match="Unexpected columns"):
        clean_dataset(source, tmp_path / "out")
