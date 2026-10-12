"""Opt-in resolver checks on an empty, already migrated loopback scratch DB.

Only synthetic identity fixtures are committed and deleted by tracked IDs. This
module does not create/migrate databases, reset sequences, disable triggers, or
claim token verification. The caller owns every fresh Engine-backed Session.
"""
from contextlib import contextmanager
from ipaddress import ip_address
import os
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, delete, event, func, inspect, insert, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session

from app.core.cognito_token_verifier import VerifiedCognitoIdentity
from app.models import Base, Restaurant, User, UserIdentityLink
from app.services.current_user import (
    CurrentUserAccessDenied, CurrentUserInconsistent, CurrentUserSessionError,
    resolve_current_user,
)

HEAD = "54e79c2ab610"
ISSUER = "https://synthetic-current-user.example/pool"
OTHER_ISSUER = "https://synthetic-current-user.example/other-pool"
SUBJECT = "SyntheticOpaqueSubject"


def scratch_database_url(raw):
    try:
        url = make_url(raw)
    except (ArgumentError, TypeError):
        raise ValueError("Invalid scratch database URL") from None
    if (url.drivername != "postgresql+psycopg"
            or url.host not in {"localhost", "127.0.0.1", "::1"}
            or not (url.database or "").startswith("restropilot_seed_test_")
            or url.query):
        raise ValueError("Unsafe scratch database destination")
    return url


def verify_scratch_connection(connection, unused_record):
    address = getattr(connection.info, "hostaddr", None)
    try:
        if not isinstance(address, str) or not ip_address(address).is_loopback:
            raise ValueError()
    except (ValueError, TypeError):
        raise ValueError("Non-loopback database peer") from None


def all_tables_empty(connection):
    return all(connection.scalar(select(func.count()).select_from(table)) == 0
               for table in Base.metadata.sorted_tables)


@pytest.fixture
def db():
    raw = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Requires an empty migrated local PostgreSQL scratch database.")
    try:
        url = scratch_database_url(raw)
    except ValueError:
        pytest.fail("Refusing non-local/non-scratch database or URL overrides.", pytrace=False)
    head = ScriptDirectory.from_config(
        Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    ).get_current_head()
    assert head == HEAD
    engine = create_engine(
        url, isolation_level="READ COMMITTED", hide_parameters=True,
        connect_args={"options": "-c lock_timeout=8000 -c statement_timeout=15000"},
    )
    event.listen(engine, "connect", verify_scratch_connection)
    owned = {"restaurants": [], "users": [], "links": []}
    setup_started = False
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_database()")) == url.database
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalars().all() == [HEAD]
            assert set(inspect(connection).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert all_tables_empty(connection)
        # Setup and yield share a cleanup boundary, including partial setup failure.
        try:
            setup_started = True
            with engine.begin() as connection:
                for name in (" Synthetic Cafe A ", " Synthetic Cafe B "):
                    owned["restaurants"].append(connection.scalar(
                        insert(Restaurant).values(name=name, currency="USD", timezone="UTC")
                        .returning(Restaurant.id)))
                cases = [
                    ("owner", 0, "owner", True, "active", ISSUER, SUBJECT),
                    ("manager", 0, "manager", True, "active", ISSUER, "SyntheticManager"),
                    ("staff", 1, "staff", True, "active", OTHER_ISSUER, SUBJECT),
                    ("disabled", 0, "staff", True, "disabled", ISSUER, "SyntheticDisabled"),
                    ("inactive", 1, "staff", False, "active", ISSUER, "SyntheticInactive"),
                    ("unsupported", 0, "admin", True, "active", ISSUER, "SyntheticUnsupported"),
                ]
                users, identities, links = {}, {}, {}
                for label, restaurant_index, role, active, state, issuer, subject in cases:
                    user_id = connection.scalar(insert(User).values(
                        restaurant_id=owned["restaurants"][restaurant_index],
                        name=f" Synthetic {label} ", email=f"synthetic-current-{label}@example.test",
                        role=role, is_active=active,
                    ).returning(User.id))
                    owned["users"].append(user_id)
                    link_id = connection.scalar(insert(UserIdentityLink).values(
                        user_id=user_id, issuer=issuer, subject=subject, state=state,
                    ).returning(UserIdentityLink.id))
                    owned["links"].append(link_id)
                    users[label], links[label] = user_id, link_id
                    identities[label] = VerifiedCognitoIdentity(issuer, subject)
            yield dict(engine=engine, users=users, links=links,
                       restaurants=owned["restaurants"], identities=identities)
        finally:
            if setup_started:
                with engine.begin() as connection:
                    connection.execute(delete(UserIdentityLink).where(UserIdentityLink.id.in_(owned["links"])))
                    connection.execute(delete(User).where(User.id.in_(owned["users"])))
                    connection.execute(delete(Restaurant).where(Restaurant.id.in_(owned["restaurants"])))
                    assert all_tables_empty(connection)
    finally:
        engine.dispose()


def database_snapshot(engine):
    """Capture all application rows and all sequence state without nextval."""
    with engine.connect() as connection:
        rows = {table.name: connection.execute(select(table).order_by(*table.primary_key.columns))
                .mappings().all() for table in Base.metadata.sorted_tables}
        sequence_names = connection.execute(text(
            "SELECT n.nspname, c.relname FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE c.relkind = 'S' AND n.nspname = current_schema() "
            "ORDER BY n.nspname, c.relname"
        )).all()
        quote = engine.dialect.identifier_preparer.quote
        sequences = {
            (schema, name): tuple(connection.execute(text(
                f"SELECT last_value, is_called FROM {quote(schema)}.{quote(name)}"
            )).one()) for schema, name in sequence_names
        }
        return rows, sequences


@contextmanager
def record_sql(engine):
    statements = []

    def record(connection, cursor, statement, parameters, context, executemany):
        # Do not retain parameters containing identities or raw IDs.
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", record)


def resolve_checked(db, identity, error=None):
    engine = db["engine"]
    before = database_snapshot(engine)
    result = None
    with Session(engine) as session:
        assert not session.in_transaction()
        with record_sql(engine) as statements:
            if error is None:
                result = resolve_current_user(session, identity)
            else:
                with pytest.raises(error) as caught:
                    resolve_current_user(session, identity)
                expected = {CurrentUserAccessDenied: "Access denied.",
                            CurrentUserInconsistent: "Unable to resolve account context."}[error]
                assert str(caught.value) == expected
                assert identity.issuer not in str(caught.value)
                assert identity.subject not in str(caught.value)
                assert caught.value.__cause__ is None
        assert len(statements) == 1 and statements[0].lstrip().upper().startswith("SELECT ")
        assert session.in_transaction()  # Resolver left transaction ownership to caller.
        assert not session.identity_map
        assert not session.new and not session.dirty and not session.deleted
    assert database_snapshot(engine) == before
    return result


def expected_context(db, label, restaurant_index, role):
    return {
        "user": {"id": db["users"][label], "name": f" Synthetic {label} ", "role": role},
        "restaurant": {"id": db["restaurants"][restaurant_index],
                       "name": f" Synthetic Cafe {'AB'[restaurant_index]} ",
                       "currency": "USD", "timezone": "UTC"},
    }


@pytest.mark.parametrize("label,restaurant_index,role", [
    ("owner", 0, "owner"), ("manager", 0, "manager"), ("staff", 1, "staff"),
])
def test_roles_exact_shape_and_preserved_names(db, label, restaurant_index, role):
    context = resolve_checked(db, db["identities"][label])
    assert context.model_dump() == expected_context(db, label, restaurant_index, role)


def test_same_opaque_subject_separate_issuers_maps_distinct_users(db):
    owner = resolve_checked(db, db["identities"]["owner"])
    staff = resolve_checked(db, db["identities"]["staff"])
    assert owner.user.id != staff.user.id
    assert owner.restaurant.id != staff.restaurant.id


@pytest.mark.parametrize("issuer,subject", [
    (ISSUER.lower().replace("pool", "POOL"), SUBJECT),
    (ISSUER, SUBJECT.lower()), (ISSUER, "SyntheticUnmapped"),
])
def test_exact_case_and_unmapped_identity_denied(db, issuer, subject):
    resolve_checked(db, VerifiedCognitoIdentity(issuer, subject), CurrentUserAccessDenied)


@pytest.mark.parametrize("label", ["disabled", "inactive", "unsupported"])
def test_disabled_inactive_and_unsupported_role_denied(db, label):
    resolve_checked(db, db["identities"][label], CurrentUserAccessDenied)


@pytest.mark.parametrize("model,field,value", [
    (User, "name", "   "), (User, "role", "   "), (User, "role", ""),
    (Restaurant, "name", "   "), (Restaurant, "currency", "usd"),
    (Restaurant, "timezone", "Unknown/Synthetic"),
])
def test_database_legal_corrupt_context_is_sanitized_and_read_only(db, model, field, value):
    row_id = db["users"]["owner"] if model is User else db["restaurants"][0]
    with db["engine"].begin() as connection:
        connection.execute(update(model).where(model.id == row_id).values(**{field: value}))
    resolve_checked(db, db["identities"]["owner"], CurrentUserInconsistent)
    # Missing foreign keys and duplicate identity keys are forbidden by the DB;
    # their resolver failures are covered using scalar facts in unit tests.


@pytest.mark.parametrize("kind", ["transaction", "connection", "connection_transaction", "pending", "dirty", "deleted"])
def test_rejected_session_zero_sql_and_caller_ownership(db, kind):
    engine = db["engine"]
    with engine.connect() as connection:
        external = connection.begin() if kind == "connection_transaction" else None
        with Session(connection if kind.startswith("connection") else engine) as session:
            pending = None
            if kind == "transaction":
                session.begin()
            elif kind == "pending":
                pending = User(restaurant_id=db["restaurants"][0], name="Synthetic pending",
                               email="synthetic-pending@example.test", role="staff")
                session.add(pending)
            elif kind in {"dirty", "deleted"}:
                pending = session.get(User, db["users"]["owner"])
                if kind == "dirty":
                    pending.name = "Synthetic uncommitted name"
                else:
                    session.delete(pending)
            before = database_snapshot(engine)
            session_transaction = session.get_transaction()
            connection_transaction = connection.get_transaction()
            with record_sql(engine) as statements:
                with pytest.raises(CurrentUserSessionError) as caught:
                    resolve_current_user(session, db["identities"]["owner"])
                assert str(caught.value) == "A new dedicated session is required."
            assert statements == []
            assert session.get_transaction() is session_transaction
            assert connection.get_transaction() is connection_transaction
            assert not connection.closed
            if session_transaction is not None:
                assert session_transaction.is_active
            if kind == "pending":
                assert pending in session.new and pending.id is None
            elif kind == "dirty":
                assert pending in session.dirty
            elif kind == "deleted":
                assert pending in session.deleted
            assert database_snapshot(engine) == before
        if external is not None:
            assert external.is_active
            external.rollback()


def test_fresh_calls_reread_committed_role_membership_disable_and_activity(db):
    assert resolve_checked(db, db["identities"]["owner"]).model_dump() == expected_context(db, "owner", 0, "owner")
    with db["engine"].begin() as connection:
        connection.execute(update(User).where(User.id == db["users"]["owner"]).values(
            role="manager", restaurant_id=db["restaurants"][1]))
    assert resolve_checked(db, db["identities"]["owner"]).model_dump() == expected_context(db, "owner", 1, "manager")
    with db["engine"].begin() as connection:
        connection.execute(update(UserIdentityLink).where(UserIdentityLink.id == db["links"]["owner"]).values(state="disabled"))
    resolve_checked(db, db["identities"]["owner"], CurrentUserAccessDenied)
    # A separate active identity makes inactivity independently observable.
    with db["engine"].begin() as connection:
        connection.execute(update(User).where(User.id == db["users"]["manager"]).values(is_active=False))
    resolve_checked(db, db["identities"]["manager"], CurrentUserAccessDenied)


def test_read_committed_staged_writer_gives_complete_old_then_new_context(db):
    engine = db["engine"]
    with engine.connect() as writer:
        transaction = writer.begin()
        try:
            writer.execute(update(User).where(User.id == db["users"]["owner"]).values(
                role="staff", restaurant_id=db["restaurants"][1]))
            # The writer is staged, not committed: a fresh reader sees the old
            # committed tuple without threads, sleeps, or timing assertions.
            old = resolve_checked(db, db["identities"]["owner"])
            assert old.model_dump() == expected_context(db, "owner", 0, "owner")
            transaction.commit()
        finally:
            if transaction.is_active:
                transaction.rollback()
    new = resolve_checked(db, db["identities"]["owner"])
    assert new.model_dump() == expected_context(db, "owner", 1, "staff")
