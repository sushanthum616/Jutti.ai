from datetime import date
from decimal import Decimal


def format_quantity(quantity: Decimal) -> str:
    """5000.0000 -> '5,000'; 2.5000 -> '2.5'; never rounds away saved precision."""
    text = f"{quantity:,.4f}".rstrip("0").rstrip(".")
    return text or "0"


def format_date_range(start: date, end: date) -> str:
    """'Jan 15, 2026', 'Sep 1 – Sep 30, 2026', or 'Dec 29, 2025 – Jan 4, 2026'."""

    def day(d: date) -> str:
        return f"{d:%b} {d.day}"

    if start == end:
        return f"{day(start)}, {start.year}"
    if start.year == end.year:
        return f"{day(start)} – {day(end)}, {end.year}"
    return f"{day(start)}, {start.year} – {day(end)}, {end.year}"


def format_money(amount: object, currency: str) -> str:
    """"$27.00" for USD; "27.00 EUR" otherwise. A minus sign goes before the symbol."""
    text = str(amount)
    sign, digits = ("-", text[1:]) if text.startswith("-") else ("", text)
    return f"{sign}${digits}" if currency == "USD" else f"{text} {currency}"
