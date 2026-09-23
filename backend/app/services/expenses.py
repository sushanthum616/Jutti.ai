from sqlalchemy.orm import Session

from app.repositories.expenses import get_expenses_for_restaurant
from app.repositories.restaurants import get_restaurant_by_id
from app.schemas import ExpenseRead


def list_restaurant_expenses(
    session: Session, restaurant_id: int
) -> list[ExpenseRead] | None:
    # None means a missing restaurant; [] means an existing one with no expenses.
    if get_restaurant_by_id(session, restaurant_id) is None:
        return None
    return [
        ExpenseRead.model_validate(row)
        for row in get_expenses_for_restaurant(session, restaurant_id)
    ]
