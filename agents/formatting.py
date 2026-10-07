from decimal import Decimal


def format_quantity(quantity: Decimal) -> str:
    """5000.0000 -> '5,000'; 2.5000 -> '2.5'; never rounds away saved precision."""
    text = f"{quantity:,.4f}".rstrip("0").rstrip(".")
    return text or "0"
