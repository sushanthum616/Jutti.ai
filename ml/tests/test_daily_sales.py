"""Behavior checks for the proposed ML sales input contract."""

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from ml.src.data.daily_sales import validate_daily_sales
from ml.src.data.generate_sample import generate_sample


@pytest.fixture
def sales():
    return pd.DataFrame(
        {
            "restaurant_id": [1, 1, 1],
            "menu_item_id": [2, 2, 2],
            "date": ["2025-01-01", "2025-01-02", "2025-01-03"],
            "quantity_sold": [3, 0, 7],
            "is_synthetic": [True, True, True],
        }
    )


def test_zero_sales_are_valid_observations(sales):
    report = validate_daily_sales(sales)
    assert report["valid"]
    assert report["quantity_sold_total"] == 10
    assert report["zero_sales_rows"] == 1


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("quantity_sold", -1),
        ("quantity_sold", "1.5"),
        ("quantity_sold", "inf"),
        ("quantity_sold", str(2**64)),
        ("quantity_sold", None),
        ("restaurant_id", 0),
        ("menu_item_id", "unknown"),
        ("date", "2025-02-30"),
        ("date", "2025-1-1"),
        ("is_synthetic", "yes"),
    ],
)
def test_rejects_invalid_values(sales, column, value):
    sales[column] = sales[column].astype(object)
    sales.loc[0, column] = value
    report = validate_daily_sales(sales)
    assert not report["valid"]
    assert any(column in error for error in report["errors"])


def test_rejects_duplicates_after_normalizing_ids(sales):
    duplicate = sales.iloc[[0]].astype(object)
    duplicate["menu_item_id"] = "02"
    assert not validate_daily_sales(pd.concat([sales, duplicate]))["valid"]


def test_missing_day_is_not_silently_treated_as_zero(sales):
    report = validate_daily_sales(sales.drop(index=1))
    assert not report["valid"]
    assert report["missing_item_days"] == 1


def test_each_restaurant_item_has_its_own_series(sales):
    other = sales.copy()
    other["restaurant_id"] = 2
    report = validate_daily_sales(pd.concat([sales, other]))
    assert report["valid"]
    assert report["item_series"] == 2


def test_rejects_mixed_real_and_synthetic_data(sales):
    sales.loc[0, "is_synthetic"] = False
    assert not validate_daily_sales(sales)["valid"]


def test_accepts_real_data_when_consistently_labeled(sales):
    sales["is_synthetic"] = False
    report = validate_daily_sales(sales)
    assert report["valid"]
    assert not report["is_synthetic"]


def test_rejects_missing_columns_and_empty_data(sales):
    assert not validate_daily_sales(sales.drop(columns="date"))["valid"]
    assert not validate_daily_sales(sales.iloc[:0])["valid"]


def test_generation_is_reproducible_and_csv_round_trip_validates(tmp_path):
    frame = generate_sample(days=14, seed=42)
    pd.testing.assert_frame_equal(frame, generate_sample(days=14, seed=42))
    assert not frame.equals(generate_sample(days=14, seed=43))
    target = tmp_path / "sales.csv"
    frame.to_csv(target, index=False)
    report = validate_daily_sales(pd.read_csv(target, dtype="string"))
    assert report["valid"]
    assert report["rows"] == 70
    assert report["item_series"] == 5
    assert report["is_synthetic"]


def test_generation_requires_positive_day_count():
    with pytest.raises(ValueError, match="days"):
        generate_sample(days=0)


def test_cli_reports_invalid_data_without_changing_source(sales, tmp_path):
    source = tmp_path / "sales.csv"
    report = tmp_path / "report.json"
    sales.drop(index=1).to_csv(source, index=False)
    original = source.read_bytes()
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ml.src.data.daily_sales",
            str(source),
            "--report",
            str(report),
        ],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert json.loads(report.read_text())["missing_item_days"] == 1
    assert source.read_bytes() == original


def test_generator_cli_refuses_to_overwrite_existing_data(tmp_path):
    source = tmp_path / "sales.csv"
    source.write_text("existing data\n")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ml.src.data.generate_sample",
            "--days",
            "1",
            "--output",
            str(source),
        ],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert source.read_text() == "existing data\n"
