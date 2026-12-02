from decimal import Decimal

import pytest

from agents.invoices.prices import PRICE_ALERT_PERCENT, price_check, price_summary
from agents.schemas.invoice import PriceCheck


def check(line_total: str, grams: str | None, unit_cost: str) -> PriceCheck | None:
    return price_check(
        Decimal(line_total), None if grams is None else Decimal(grams), Decimal(unit_cost)
    )


def test_a_price_rise_above_the_threshold_is_an_alert():
    # Atta: 2 bags x $14.75 = $29.50 for 20 kg -> $1.48/kg vs $0.60/kg on file.
    result = check("29.50", "20000", "0.0006")

    assert result.direction == "up"
    assert result.alert is True
    assert result.change_percent == "145.8"
    assert result.invoice_per_kg == "1.48"
    assert result.on_file_per_kg == "0.60"
    assert result.text == "Price up 145.8%: $1.48/kg on this invoice vs $0.60/kg on file."


def test_a_price_drop_above_the_threshold_is_an_alert():
    # Basmati: $55.50 for 30 kg -> $1.85/kg vs $2.80/kg on file.
    result = check("55.50", "30000", "0.0028")

    assert result.direction == "down"
    assert result.alert is True
    assert result.change_percent == "-33.9"
    assert result.text == "Price down 33.9%: $1.85/kg on this invoice vs $2.80/kg on file."


def test_a_same_price_is_not_an_alert():
    result = check("11.00", "10000", "0.0011")

    assert result.direction == "same"
    assert result.alert is False
    assert result.change_percent == "0.0"
    assert result.text == "Same price as on file ($1.10/kg)."


def test_a_small_change_is_shown_but_not_an_alert():
    # Potato: $14.25 for 15 kg -> $0.95/kg vs $1.00/kg on file: -5%.
    result = check("14.25", "15000", "0.0010")

    assert result.direction == "down"
    assert result.alert is False
    assert result.change_percent == "-5.0"


def test_the_threshold_itself_is_an_alert():
    assert PRICE_ALERT_PERCENT == Decimal("10")
    assert check("11.00", "1000", "0.0100").alert is True  # exactly +10%
    assert check("10.99", "1000", "0.0100").alert is False  # +9.9%


@pytest.mark.parametrize(
    ("line_total", "grams", "unit_cost"),
    [
        ("10.00", "1000", "0"),  # no cost on file
        ("10.00", None, "0.0100"),  # grams unknown (litres)
        ("10.00", "0", "0.0100"),  # no weight
        ("0", "1000", "0.0100"),  # free line (sample, credit)
        ("-5.00", "1000", "0.0100"),  # a credit line
    ],
)
def test_no_comparison_without_a_price_on_both_sides(line_total, grams, unit_cost):
    assert check(line_total, grams, unit_cost) is None


def test_summary_counts_alerts_only():
    up = check("29.50", "20000", "0.0006")
    down = check("55.50", "30000", "0.0028")
    small = check("14.25", "15000", "0.0010")

    assert price_summary([up, down, small, None]) == "Prices: 1 up, 1 down vs the cost on file."
    assert price_summary([up]) == "Prices: 1 up vs the cost on file."
    assert price_summary([small, None]) == ""
