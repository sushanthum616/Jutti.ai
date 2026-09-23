from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Expense


def get_expenses_for_restaurant(session: Session, restaurant_id: int) -> list[Expense]:
    return list(session.scalars(
        select(Expense)
        .where(Expense.restaurant_id == restaurant_id)
        .order_by(Expense.id)
    ))
