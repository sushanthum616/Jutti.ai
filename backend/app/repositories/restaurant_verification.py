"""Core statements for verification claims; no operational membership writes."""
import hashlib
import json

from sqlalchemy import insert, select, text, update

from app.models.restaurant_verification import (
    RestaurantVerificationRequestRecord, RestaurantVerificationReview,
)

REQUEST = RestaurantVerificationRequestRecord.__table__
REVIEW = RestaurantVerificationReview.__table__


def lock_command(session, kind, command_ref):
    _lock(session, ["restaurant_verification", kind, str(command_ref)])


def lock_applicant(session, issuer, subject):
    _lock(session, ["restaurant_verification_applicant", issuer, subject])


def _lock(session, parts):
    encoded = json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()
    key = int.from_bytes(hashlib.sha256(encoded).digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


def submission_by_command(session, command_ref):
    return session.execute(select(REQUEST).where(REQUEST.c.command_ref == command_ref)).mappings().one_or_none()


def submission_by_applicant(session, issuer, subject):
    return session.execute(select(REQUEST).where(
        REQUEST.c.issuer == issuer, REQUEST.c.subject == subject,
    )).mappings().one_or_none()


def insert_submission(session, values):
    return session.execute(insert(REQUEST).values(**values).returning(*REQUEST.c)).mappings().one()


def lock_submission(session, request_id):
    return session.execute(select(REQUEST).where(REQUEST.c.id == request_id)
                           .with_for_update()).mappings().one_or_none()


def review_by_command(session, command_ref):
    return session.execute(select(REVIEW).where(REVIEW.c.command_ref == command_ref)).mappings().one_or_none()


def review_by_request(session, request_id):
    return session.execute(select(REVIEW).where(REVIEW.c.request_id == request_id)).mappings().one_or_none()


def insert_review(session, values):
    return session.execute(insert(REVIEW).values(**values).returning(*REVIEW.c)).mappings().one()


def finish_review(session, request_id, decision, reviewed_at):
    return session.execute(update(REQUEST).where(
        REQUEST.c.id == request_id, REQUEST.c.version == 1,
        REQUEST.c.state == "pending_review",
    ).values(state=decision, version=2, reviewed_at=reviewed_at)
      .returning(*REQUEST.c)).mappings().one_or_none()


def own_snapshot(session, issuer, subject):
    columns = [column.label("review_" + column.name) for column in REVIEW.c]
    row = session.execute(select(*REQUEST.c, *columns).select_from(
        REQUEST.outerjoin(REVIEW, REVIEW.c.request_id == REQUEST.c.id),
    ).where(REQUEST.c.issuer == issuer, REQUEST.c.subject == subject)).mappings().one_or_none()
    if row is None:
        return None
    request = {column.name: row[column.name] for column in REQUEST.c}
    review = ({column.name: row["review_" + column.name] for column in REVIEW.c}
              if row["review_id"] is not None else None)
    return request, review
