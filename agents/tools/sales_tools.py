from langchain_core.tools import tool


@tool
def get_daily_sales(date: str = "today") -> dict:
    """Get the restaurant's total sales, order count, and top-selling item for a given date.

    Args:
        date: The date to look up, e.g. "2026-09-22" or "today". Defaults to "today".
    """
    # Fixed fake data for the Day 1 vertical slice. Replace with a real
    # backend-backed tool once the sales/orders endpoint exists (roadmap week 5).
    return {
        "date": date,
        "total_sales_usd": 4820.50,
        "total_orders": 132,
        "top_item": "Margherita Pizza",
        "is_synthetic": True,
    }
