"""Opt-in persistence checks; these do not exercise cancellation lifecycle behavior."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, delete, func, inspect, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from app.models import Base, Order, OrderCancellation, Restaurant, User
from app.seed import seed_demo


@pytest.fixture
def cancellation_db():
    raw = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Requires an empty, migrated local PostgreSQL scratch database.")
    url = make_url(raw)
    if (url.get_backend_name() != "postgresql"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or not (url.database or "").startswith("restropilot_seed_test_")):
        pytest.fail("Refusing to test outside a local restropilot_seed_test_* database.", pytrace=False)
    head = ScriptDirectory.from_config(
        Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    ).get_current_head()
    assert head == "54e79c2ab610"
    engine = create_engine(url, hide_parameters=True, connect_args={
        "options": "-c lock_timeout=5000 -c statement_timeout=10000",
    })
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_database()")) == url.database
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == head
            assert set(inspect(connection).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert all(connection.scalar(select(func.count()).select_from(table)) == 0
                       for table in Base.metadata.sorted_tables)
            connection.rollback()
            transaction = connection.begin()
            try:
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    with session.begin():
                        seed_demo(session)
                restaurant = connection.scalar(select(Restaurant.id))
                user = connection.scalar(select(User.id))
                # Explicit open order, independent of the demo's completed sales.
                order = connection.scalar(Order.__table__.insert().values(
                    restaurant_id=restaurant, recorded_by_user_id=user,
                ).returning(Order.id))
                other_restaurant = connection.scalar(Restaurant.__table__.insert().values(
                    name="Cancellation synthetic restaurant", currency="USD", timezone="UTC",
                ).returning(Restaurant.id))
                other_user = connection.scalar(User.__table__.insert().values(
                    restaurant_id=other_restaurant, name="Synthetic cancellation actor",
                    email="cancellation@example.test", role="manager",
                ).returning(User.id))
                other_order = connection.scalar(Order.__table__.insert().values(
                    restaurant_id=other_restaurant,
                ).returning(Order.id))
                yield {"connection": connection, "restaurant": restaurant, "user": user,
                       "order": order, "other_restaurant": other_restaurant,
                       "other_user": other_user, "other_order": other_order}
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def evidence(db, **overrides):
    values = {"restaurant_id": db["restaurant"], "order_id": db["order"],
              "cancelled_by_user_id": db["user"], "cancellation_reason": "Synthetic cancellation",
              "idempotency_key": uuid4(), "request_fingerprint": "a" * 64}
    values.update(overrides)
    return db["connection"].scalar(
        OrderCancellation.__table__.insert().values(**values).returning(OrderCancellation.id)
    )


def rejected(db, action, sqlstate, constraint=None):
    with pytest.raises((IntegrityError, DataError)) as caught:
        with db["connection"].begin_nested():
            action()
    assert caught.value.orig.sqlstate == sqlstate
    if constraint:
        assert caught.value.orig.diag.constraint_name == constraint


def snapshot(db):
    return {table.name: list(db["connection"].execute(select(table).order_by(table.c.id)).tuples())
            for table in Base.metadata.sorted_tables}


def test_live_schema_matches_all_models(cancellation_db):
    context = MigrationContext.configure(cancellation_db["connection"], opts={
        "compare_type": True, "compare_server_default": True,
    })
    assert compare_metadata(context, Base.metadata) == []
    inspector = inspect(cancellation_db["connection"])
    columns = inspector.get_columns("order_cancellations")
    assert len(columns) == 8
    assert all(not column["nullable"] for column in columns)
    assert inspector.get_pk_constraint("order_cancellations")["constrained_columns"] == ["id"]
    assert all(fk["options"]["ondelete"] == "RESTRICT"
               for fk in inspector.get_foreign_keys("order_cancellations"))


def test_inserting_evidence_does_not_cancel_or_change_other_records(cancellation_db):
    db = cancellation_db
    before = snapshot(db)
    identifier = evidence(db)
    after = snapshot(db)
    for name in before.keys() - {"order_cancellations"}:
        assert after[name] == before[name]
    assert len(after["order_cancellations"]) == 1
    assert db["connection"].scalar(select(Order.status).where(Order.id == db["order"])) == "open"
    assert identifier > 0


def test_scoped_order_uniqueness_and_explicit_primary_key(cancellation_db):
    db = cancellation_db
    identifier = evidence(db)
    rejected(db, lambda: evidence(db), "23505", "uq_order_cancellations_restaurant_order")
    rejected(db, lambda: evidence(db, id=identifier, restaurant_id=db["other_restaurant"],
                                 order_id=db["other_order"], cancelled_by_user_id=db["other_user"]),
             "23505", "order_cancellations_pkey")


def test_key_unique_per_restaurant_but_reusable_in_other_restaurant(cancellation_db):
    db = cancellation_db
    key = uuid4()
    evidence(db, idempotency_key=key)
    another_order = db["connection"].scalar(Order.__table__.insert().values(
        restaurant_id=db["restaurant"],
    ).returning(Order.id))
    rejected(db, lambda: evidence(db, order_id=another_order, idempotency_key=key),
             "23505", "uq_order_cancellations_restaurant_idempotency")
    evidence(db, restaurant_id=db["other_restaurant"], order_id=db["other_order"],
             cancelled_by_user_id=db["other_user"], idempotency_key=key)
    assert db["connection"].scalar(select(func.count()).select_from(OrderCancellation)) == 2


@pytest.mark.parametrize("field,source,constraint", [
    ("order_id", "other_order", "fk_order_cancellations_restaurant_order"),
    ("cancelled_by_user_id", "other_user", "fk_order_cancellations_restaurant_user"),
])
def test_cross_restaurant_parents_rejected(cancellation_db, field, source, constraint):
    rejected(cancellation_db, lambda: evidence(cancellation_db, **{field: cancellation_db[source]}),
             "23503", constraint)


@pytest.mark.parametrize("field,constraint", [
    ("order_id", "fk_order_cancellations_restaurant_order"),
    ("cancelled_by_user_id", "fk_order_cancellations_restaurant_user"),
])
def test_missing_parents_rejected(cancellation_db, field, constraint):
    rejected(cancellation_db, lambda: evidence(cancellation_db, **{field: 2147483647}),
             "23503", constraint)


def test_missing_restaurant_is_rejected(cancellation_db):
    rejected(cancellation_db, lambda: evidence(cancellation_db, restaurant_id=2147483647), "23503")


@pytest.mark.parametrize("model,identifier,constraint", [
    (Order, "other_order", "fk_order_cancellations_restaurant_order"),
    (User, "other_user", "fk_order_cancellations_restaurant_user"),
])
def test_evidence_restricts_parent_deletion(cancellation_db, model, identifier, constraint):
    db = cancellation_db
    evidence(db, restaurant_id=db["other_restaurant"], order_id=db["other_order"],
             cancelled_by_user_id=db["other_user"])
    rejected(db, lambda: db["connection"].execute(delete(model).where(model.id == db[identifier])),
             "23503", constraint)


@pytest.mark.parametrize("field", [
    "id", "restaurant_id", "order_id", "cancelled_by_user_id", "cancelled_at",
    "cancellation_reason", "idempotency_key", "request_fingerprint",
])
def test_all_fields_required(cancellation_db, field):
    rejected(cancellation_db, lambda: evidence(cancellation_db, **{field: None}), "23502")


@pytest.mark.parametrize("reason", ["", " ", "\t\r\n"])
def test_blank_reason_rejected(cancellation_db, reason):
    rejected(cancellation_db, lambda: evidence(cancellation_db, cancellation_reason=reason),
             "23514", "ck_order_cancellations_reason")


@pytest.mark.parametrize("fingerprint", ["a" * 63, "A" * 64, "g" * 64, " " * 64])
def test_fingerprint_requires_lowercase_sha256_shape(cancellation_db, fingerprint):
    rejected(cancellation_db, lambda: evidence(cancellation_db, request_fingerprint=fingerprint),
             "23514", "ck_order_cancellations_fingerprint")


@pytest.mark.parametrize("field,value", [
    ("cancellation_reason", "x" * 501), ("request_fingerprint", "a" * 65),
])
def test_text_length_limits(cancellation_db, field, value):
    rejected(cancellation_db, lambda: evidence(cancellation_db, **{field: value}), "22001")


def test_maximum_reason_and_uuid_round_trip(cancellation_db):
    db = cancellation_db
    key = uuid4()
    identifier = evidence(db, cancellation_reason="x" * 500, idempotency_key=key)
    row = db["connection"].execute(select(OrderCancellation.__table__).where(
        OrderCancellation.id == identifier,
    )).one()
    assert row.idempotency_key == key
    assert row.cancellation_reason == "x" * 500
    assert row.cancelled_at.utcoffset() is not None
    rejected(db, lambda: db["connection"].execute(text(
        "UPDATE order_cancellations SET idempotency_key = CAST('invalid' AS uuid) WHERE id = :id"
    ), {"id": identifier}), "22P02")


def test_omitted_key_has_no_implicit_generation(cancellation_db):
    db = cancellation_db
    rejected(db, lambda: db["connection"].execute(OrderCancellation.__table__.insert().values(
        restaurant_id=db["restaurant"], order_id=db["order"], cancelled_by_user_id=db["user"],
        cancellation_reason="Synthetic cancellation", request_fingerprint="a" * 64,
    )), "23502")


def test_timestamp_uses_insertion_clock_and_does_not_auto_update(cancellation_db):
    db = cancellation_db
    transaction_started = db["connection"].scalar(text("SELECT transaction_timestamp()"))
    db["connection"].execute(text("SELECT pg_sleep(0.01)"))
    before_insert = db["connection"].scalar(text("SELECT clock_timestamp()"))
    identifier = evidence(db)
    recorded = db["connection"].scalar(select(OrderCancellation.cancelled_at).where(
        OrderCancellation.id == identifier,
    ))
    after_insert = db["connection"].scalar(text("SELECT clock_timestamp()"))
    assert transaction_started < before_insert <= recorded <= after_insert
    # Persistence alone does not promise immutable evidence; service rules will.
    db["connection"].execute(update(OrderCancellation).where(OrderCancellation.id == identifier).values(
        cancellation_reason="Changed synthetic persistence value",
    ))
    assert db["connection"].scalar(select(OrderCancellation.cancelled_at).where(
        OrderCancellation.id == identifier,
    )) == recorded
