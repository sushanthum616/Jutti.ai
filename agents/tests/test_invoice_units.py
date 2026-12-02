from decimal import Decimal

import pytest

from agents.invoices.units import to_grams


@pytest.mark.parametrize(
    ("quantity", "unit", "description", "grams", "shown"),
    [
        ("10", "kg", "Yellow onions", "10000", "10 kg = 10,000 g"),
        ("1.5", "kg", "Fresh ginger root", "1500", "1.5 kg = 1,500 g"),
        ("250", "g", "Saffron", "250", "250 g"),
        ("18.5", "lb", "Chicken breast", "8391.4588", "18.5 lb = 8,391.4588 g"),
        ("3", "bag 10 kg", "Basmati Rice Extra Long Grain", "30000", "3 × 10 kg = 30,000 g"),
        ("2", "case (6 x 1 kg)", "Sultanas Seedless", "12000", "2 × (6 × 1 kg) = 12,000 g"),
        ("2", "bag", "Basmati rice, 20 kg bag", "40000", "2 × 20 kg = 40,000 g"),
        ("2", "sack", "Onions, yellow, 50 lb sack", "45359.237", "2 × 50 lb = 45,359.237 g"),
        ("4", "", "Mango chutney 340g", "1360", "4 × 340 g = 1,360 g"),
        ("10", "pack", "Papadums, plain, 400 g", "4000", "10 × 400 g = 4,000 g"),
        ("8", "tub", "Plain yogurt, 32 oz", "7257.4779", "8 × 32 oz = 7,257.4779 g"),
        ("24", "LB", "Unsalted butter, 1 lb block", "10886.2169", "24 lb = 10,886.2169 g"),
    ],
)
def test_weights_convert_to_grams(quantity, unit, description, grams, shown):
    result = to_grams(Decimal(quantity), unit, description)
    assert result.grams == Decimal(grams)
    assert result.text == shown


def test_the_unit_wins_over_a_weight_in_the_description():
    # 24 lb of butter sold as 1 lb blocks: the unit already says lb.
    assert to_grams(Decimal("24"), "lb", "Butter, 1 lb block").grams == Decimal("10886.2169")


@pytest.mark.parametrize(
    ("unit", "description", "reason"),
    [
        ("jug 20 L", "Vegetable Oil", "Volume (20 L)"),
        ("qt", "Heavy (double) cream, 1 qt", "Volume (qt)"),
        ("carton", "Double cream, 1 L carton", "Volume (1 L)"),
        ("bunch", "Mint", "isn't a weight"),
        ("can", "Chopped tomatoes, #10 can", "isn't a weight"),
        ("", "Mint fresh bunch", "isn't a weight"),
    ],
)
def test_volumes_and_counts_need_the_manager(unit, description, reason):
    result = to_grams(Decimal("2"), unit, description)
    assert result.grams is None
    assert reason in result.text
    assert "enter" in result.text


def test_zero_or_negative_quantities_are_not_converted():
    assert to_grams(Decimal("0"), "kg", "Onion").grams is None
    assert to_grams(Decimal("-1"), "kg", "Onion").grams is None


def test_grams_are_rounded_to_the_backends_four_places():
    result = to_grams(Decimal("1"), "oz", "Turmeric")
    assert result.grams == Decimal("28.3495")
    assert -result.grams.as_tuple().exponent <= 4
