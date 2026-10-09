"""Fresh Core restaurant context for a caller-owned inventory read snapshot."""

from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Restaurant


def load_waste_report_restaurant(session: Session, restaurant_id: int):
    return session.execute(
        select(Restaurant.id, Restaurant.timezone).where(Restaurant.id == restaurant_id)
    ).mappings().one_or_none()
