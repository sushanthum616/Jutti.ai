"""One scalar identity/User/Restaurant read; no ORM identity-cache loading."""
from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models.restaurant import Restaurant
from app.models.user import User
from app.models.user_identity_link import UserIdentityLink


class CurrentUserReadSessionError(Exception):
    """Unsupported effective session binding; no connection has been opened."""


def get_current_user_rows(
    session: Session, issuer: str, subject: str,
) -> list[Mapping]:
    """Consume all matches within no_autoflush, preserving missing joined facts."""
    link = UserIdentityLink.__table__
    user = User.__table__
    restaurant = Restaurant.__table__
    statement = select(
        link.c.id.label("link_id"), link.c.user_id.label("link_user_id"),
        link.c.issuer, link.c.subject, link.c.state, link.c.lifecycle_version,
        link.c.created_at, link.c.updated_at,
        user.c.id.label("user_id"), user.c.restaurant_id.label("user_restaurant_id"),
        user.c.name.label("user_name"), user.c.role, user.c.is_active.label("user_is_active"),
        restaurant.c.id.label("restaurant_id"), restaurant.c.name.label("restaurant_name"),
        restaurant.c.currency, restaurant.c.timezone,
    ).select_from(
        link.outerjoin(user, link.c.user_id == user.c.id).outerjoin(
            restaurant, user.c.restaurant_id == restaurant.c.id,
        )
    ).where(link.c.issuer == issuer, link.c.subject == subject)
    # Inspect the effective table/clause binding without connecting. A newly
    # created Session can otherwise inherit an external Connection transaction.
    try:
        bind = session.get_bind(clause=statement)
        if not isinstance(bind, Engine):
            raise CurrentUserReadSessionError()
    except Exception:
        raise CurrentUserReadSessionError() from None
    with session.no_autoflush:
        return list(session.execute(statement, bind_arguments={"bind": bind}).mappings())
