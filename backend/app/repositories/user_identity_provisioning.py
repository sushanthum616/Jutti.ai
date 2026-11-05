"""Identity lifecycle SQL; the service owns authorization and transactions."""
import hashlib

from sqlalchemy import func, insert, or_, select, text, update
from app.models import User, UserIdentityEvent, UserIdentityLink


def lock_identity_command(session, command_ref):
    # Shared namespace/order for future lifecycle writers: command -> User -> link.
    key = int.from_bytes(hashlib.sha256(
        ("restropilot.identity.command:" + str(command_ref)).encode("ascii")
    ).digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


def lock_identity_user(session, user_id):
    return session.execute(select(User.__table__).where(User.id == user_id)
        .with_for_update()).mappings().one_or_none()


def lock_identity_claims(session, user_id, issuer, subject):
    return list(session.execute(select(UserIdentityLink.__table__).where(or_(
        UserIdentityLink.user_id == user_id,
        (UserIdentityLink.issuer == issuer) & (UserIdentityLink.subject == subject),
    )).order_by(UserIdentityLink.id).with_for_update()).mappings())


def get_identity_command(session, command_ref):
    return session.execute(select(UserIdentityEvent.__table__).where(
        UserIdentityEvent.command_ref == command_ref)).mappings().one_or_none()


def get_identity_history(session, link_id):
    return list(session.execute(select(UserIdentityEvent.__table__).where(
        UserIdentityEvent.link_id == link_id).order_by(UserIdentityEvent.id)).mappings())


def insert_identity_link(session, **values):
    return session.execute(insert(UserIdentityLink).values(**values)
        .returning(UserIdentityLink.__table__)).mappings().one()


def insert_identity_event(session, **values):
    return session.execute(insert(UserIdentityEvent).values(**values)
        .returning(UserIdentityEvent.__table__)).mappings().one()


def activate_identity_link(session, link_id, expected_version):
    return session.execute(update(UserIdentityLink.__table__).where(
        UserIdentityLink.id == link_id, UserIdentityLink.state == "disabled",
        UserIdentityLink.lifecycle_version == expected_version,
    ).values(state="active", lifecycle_version=expected_version + 1,
             updated_at=func.clock_timestamp()).returning(UserIdentityLink.__table__)
    ).mappings().one_or_none()
