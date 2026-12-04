"""Private read-only observations for manual development onboarding review.

Observed records are not approval, provider confirmation, or an authorization
grant. This command never provisions accounts or changes application records.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import stat
import sys
from uuid import UUID

from sqlalchemy import and_, create_engine, event, or_, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.dev_auth import selected_database_url
from app.identity_admin import verify_execution_principal
from app.models import User, Restaurant, UserIdentityLink, UserIdentityEvent
from app.models.restaurant_verification import RestaurantVerificationRequestRecord, RestaurantVerificationReview
from app.schemas.user_identity import UserIdentityCreateRequest
from app.services import restaurant_verification as verification
from app.services.user_identity_create import match_identity_create_evidence
from app.services.user_identity_provisioning import _target

MAX_OUTPUT_BYTES = 64 * 1024
MAX_RECORDS = 200
MODELS = (RestaurantVerificationRequestRecord, RestaurantVerificationReview,
          User, Restaurant, UserIdentityLink, UserIdentityEvent)


class InspectionError(ValueError):
    """Fixed public inspection failure."""


def _reject():
    raise InspectionError("Development onboarding inspection failed.") from None


def _request_id(value):
    if type(value) is UUID:
        return value
    if type(value) is str:
        try:
            parsed = UUID(value)
            if str(parsed) == value.lower():
                return parsed
        except ValueError:
            pass
    _reject()


def _user_id(value):
    # argparse uses a distinct converter; internal calls never coerce booleans.
    if type(value) is not int or not 1 <= value <= 2147483647:
        _reject()
    return value


def _cli_user_id(value):
    if not value.isascii() or not value.isdecimal():
        _reject()
    return _user_id(int(value))


def _guard(session):
    try:
        if (not isinstance(session, Session) or session.in_transaction()
                or session.new or session.dirty or session.deleted
                or getattr(session.get_bind, "__func__", None) is not Session.get_bind):
            _reject()
        engine = session.get_bind()
        if not isinstance(engine, Engine) or engine.dialect.name != "postgresql":
            _reject()
        for model in MODELS:
            if (session.get_bind(mapper=model) is not engine
                    or session.get_bind(clause=model.__table__) is not engine):
                _reject()
    except Exception:
        _reject()


def _one(session, statement):
    row = session.execute(statement).mappings().one_or_none()
    return dict(row) if row is not None else None


def _many(session, statement):
    rows = [dict(row) for row in session.execute(statement.limit(MAX_RECORDS + 1)).mappings().all()]
    if len(rows) > MAX_RECORDS:
        _reject()
    return rows


def _json_value(value):
    if isinstance(value, (UUID, datetime)):
        return str(value)
    raise TypeError("Unsupported observed value")


def _encoded(value):
    body = json.dumps(value, default=_json_value, ensure_ascii=False,
                      allow_nan=False, sort_keys=True, indent=2).encode("utf-8")
    if len(body) > MAX_OUTPUT_BYTES:
        _reject()
    return body


def _collect(session, request_id, user_id):
    requests = RestaurantVerificationRequestRecord.__table__
    reviews = RestaurantVerificationReview.__table__
    users, restaurants = User.__table__, Restaurant.__table__
    links, events = UserIdentityLink.__table__, UserIdentityEvent.__table__
    row = _one(session, select(requests).where(requests.c.id == request_id))
    if row is None:
        _reject()
    snapshot = verification._snapshot(row)
    if snapshot.id != request_id:
        _reject()
    review = _one(session, select(reviews).where(reviews.c.request_id == request_id))
    verification._review_consistency(snapshot, review)
    receipt = verification._receipt(review) if review is not None else None
    user = _one(session, select(users).where(users.c.id == user_id))
    current_target = _target(user, user_id)
    if current_target.user_id != user_id or user["id"] != user_id:
        _reject()
    restaurant = _one(session, select(restaurants).where(restaurants.c.id == current_target.restaurant_id))
    if (restaurant is None or type(restaurant["id"]) is not int
            or restaurant["id"] != current_target.restaurant_id):
        _reject()
    identity_links = _many(session, select(links).where(or_(
        links.c.user_id == user_id,
        and_(links.c.issuer == snapshot.issuer, links.c.subject == snapshot.subject)
    )).order_by(links.c.id))
    identity_events = _many(session, select(events).where(or_(
        events.c.user_id == user_id,
        and_(events.c.issuer == snapshot.issuer, events.c.subject == snapshot.subject)
    )).order_by(events.c.id))
    if len(identity_links) + len(identity_events) > MAX_RECORDS:
        _reject()
    # Retain all observed conflicts; never silently reinterpret them as approval.
    for record in identity_links + identity_events:
        if (record["user_id"] != user_id
                and (record["issuer"], record["subject"]) != (snapshot.issuer, snapshot.subject)):
            _reject()
    anchors = []
    for record in identity_events:
        if (record["action"] == "create" and record["outcome"] == "applied"
                and record["user_id"] == user_id
                and (record["issuer"], record["subject"]) == (snapshot.issuer, snapshot.subject)):
            original = UserIdentityCreateRequest.model_validate({
                name: record[name] for name in UserIdentityCreateRequest.model_fields})
            if not match_identity_create_evidence(record, record["operator_ref"], original):
                _reject()
            anchors.append(dict(create_event_id=record["id"], create_command_ref=record["command_ref"],
                                link_id=record["link_id"], approval_ref=record["approval_ref"],
                                request_fingerprint=record["request_fingerprint"]))
    observed = dict(kind="restropilot-development-verified-identity-inspection", version=1,
                    observations_only=True, request=snapshot.model_dump(mode="json"),
                    review=None if receipt is None else {
                        **receipt.model_dump(mode="json"), "review_fingerprint": review["review_fingerprint"]},
                    user=user, restaurant=restaurant, identity_links=identity_links,
                    identity_events=identity_events, create_event_anchors=anchors)
    # Bound and return JSON-safe observations, never a ready-to-run enrollment.
    return json.loads(_encoded(observed))


def inspect_records(session, *, request_id, user_id):
    """Own one fresh read-only repeatable snapshot; return bounded observations.

    Caller owns Session lifetime. Successful and failed reads both roll back the
    inspection transaction. Existing transactions and alternate binds are rejected.
    """
    request_id, user_id = _request_id(request_id), _user_id(user_id)
    _guard(session)
    try:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        session.execute(text("SET TRANSACTION READ ONLY"))
        session.execute(text("SET LOCAL statement_timeout = '5s'"))
        session.execute(text("SET LOCAL lock_timeout = '1s'"))
        return _collect(session, request_id, user_id)
    finally:
        session.rollback()


def _output_parent(filename):
    path = Path(filename)
    if not path.is_absolute() or not path.name:
        _reject()
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != 1000 or stat.S_IMODE(info.st_mode) != 0o700:
            _reject()
        # Early check avoids database access for an already occupied output leaf.
        try:
            os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            return path.name, directory
        _reject()
    except Exception:
        os.close(directory)
        raise


def _write_output(directory, leaf, observed):
    body = _encoded(observed)
    parent = os.fstat(directory)
    if parent.st_uid != 1000 or stat.S_IMODE(parent.st_mode) != 0o700:
        _reject()
    fd = os.open(leaf, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                 0o600, dir_fd=directory)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 1000
                or stat.S_IMODE(info.st_mode) != 0o600):
            _reject()
        with os.fdopen(fd, "wb", closefd=False) as output:
            output.write(body)
            output.flush()
            os.fsync(fd)
    except Exception:
        # A concurrent rename must never make cleanup remove another file.
        current = os.stat(leaf, dir_fd=directory, follow_symlinks=False)
        created = os.fstat(fd)
        if (current.st_dev, current.st_ino) == (created.st_dev, created.st_ino):
            os.unlink(leaf, dir_fd=directory)
        raise
    finally:
        os.close(fd)


def execute(args):
    verify_execution_principal()
    request_id, user_id = _request_id(args.request_id), _user_id(args.user_id)
    if any(os.environ.get(key) for key in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS")):
        _reject()
    url = selected_database_url(args.database_env)
    leaf, directory = _output_parent(args.output)
    try:
        engine = create_engine(url, hide_parameters=True, echo=False, connect_args={"connect_timeout": 3})
        try:
            @event.listens_for(engine, "connect")
            def local_peer(connection, connection_record):
                if connection.info.hostaddr != "127.0.0.1":
                    _reject()

            with Session(engine) as session:
                observed = inspect_records(session, request_id=request_id, user_id=user_id)
            verify_execution_principal()
            _write_output(directory, leaf, observed)
        finally:
            engine.dispose()
    finally:
        os.close(directory)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        _reject()


def main(argv=None):
    parser = _Parser(description=__doc__)
    parser.add_argument("--request-id", required=True, type=_request_id)
    parser.add_argument("--user-id", required=True, type=_cli_user_id)
    parser.add_argument("--database-env", required=True)
    parser.add_argument("--output", required=True)
    try:
        execute(parser.parse_args(argv))
        print("Inspection saved.")
        return 0
    except Exception:
        print("Development onboarding inspection failed; no inspection confirmed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
