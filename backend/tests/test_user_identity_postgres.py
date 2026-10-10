"""Opt-in persistence checks on an empty already migrated local scratch DB.

No database creation/migrations. Synthetic records roll back per test. Constraints
cannot enforce append-only evidence, canonical hashing, observed-state agreement,
session authorization, or atomic audit/service writes. No lifecycle is executed.
"""
from ipaddress import ip_address
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, delete, event, func, inspect, insert, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, DBAPIError
from app.models import Base, Ingredient, Inventory, Order, Restaurant, User, UserIdentityEvent, UserIdentityLink


def scratch_database_url(raw):
    try:
        url = make_url(raw)
    except (ArgumentError, TypeError):
        raise ValueError("Invalid scratch database URL") from None
    if (url.drivername != "postgresql+psycopg"
            or url.host not in {"localhost", "127.0.0.1", "::1"}
            or not (url.database or "").startswith("restropilot_seed_test_") or url.query):
        raise ValueError("Unsafe scratch database destination")
    return url


def require_loopback_address(address):
    try:
        if not isinstance(address, str) or not ip_address(address).is_loopback:
            raise ValueError("Non-loopback database peer")
    except (ValueError, TypeError):
        raise ValueError("Non-loopback database peer") from None


def verify_scratch_connection(connection, unused_record):
    require_loopback_address(getattr(connection.info, "hostaddr", None))


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "[::1]"])
def test_guard_accepts_plain_local_url(host):
    assert scratch_database_url(f"postgresql+psycopg://{host}/restropilot_seed_test_identity").database == "restropilot_seed_test_identity"


@pytest.mark.parametrize("raw", [
    "invalid", None, "postgresql://localhost/restropilot_seed_test_identity",
    "postgresql+psycopg://remote.example/restropilot_seed_test_identity",
    "postgresql+psycopg://localhost/restropilot", "postgresql+psycopg:///restropilot_seed_test_identity",
] + [f"postgresql+psycopg://localhost/restropilot_seed_test_identity?{query}" for query in (
    "host=remote.example", "hostaddr=203.0.113.1", "service=other", "options=-c%20search_path=other",
)])
def test_guard_rejects_unsafe_targets_and_overrides(raw):
    with pytest.raises(ValueError):
        scratch_database_url(raw)


@pytest.mark.parametrize("address", ["127.0.0.1", "::1"])
def test_guard_accepts_effective_loopback_peer(address):
    require_loopback_address(address)


@pytest.mark.parametrize("address", [None, "", "localhost", "invalid", "203.0.113.1", "172.18.0.2", b"127.0.0.1", 2130706433])
def test_guard_rejects_unverified_peer(address):
    with pytest.raises(ValueError):
        require_loopback_address(address)


def all_tables_empty(c):
    return all(c.scalar(select(func.count()).select_from(t)) == 0 for t in Base.metadata.sorted_tables)


@pytest.fixture
def db():
    raw = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("Requires an empty migrated local PostgreSQL scratch database.")
    try:
        url = scratch_database_url(raw)
    except ValueError:
        pytest.fail("Refusing non-local/non-scratch database or URL overrides.", pytrace=False)
    head = ScriptDirectory.from_config(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))).get_current_head()
    assert head == "54e79c2ab610"
    engine = create_engine(url, hide_parameters=True, connect_args={"options": "-c lock_timeout=8000 -c statement_timeout=15000"})
    # Applied to every new DBAPI connection, before any fixture SQL.
    event.listen(engine, "connect", verify_scratch_connection)
    try:
        with engine.connect() as c:
            assert c.scalar(text("SELECT current_database()")) == url.database
            assert c.execute(text("SELECT version_num FROM alembic_version")).scalars().all() == [head]
            assert set(inspect(c).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
            assert all_tables_empty(c)
            c.rollback()
            outer = c.begin()
            try:
                restaurants = [c.scalar(insert(Restaurant).values(name=f"Identity restaurant {i}", currency="USD", timezone="UTC").returning(Restaurant.id)) for i in range(2)]
                users = [c.scalar(insert(User).values(restaurant_id=restaurants[i // 2], name=f"Identity user {i}", email=f"identity-{i}@example.test", role="owner" if i % 2 else "staff", is_active=i != 3).returning(User.id)) for i in range(4)]
                ingredient = c.scalar(insert(Ingredient).values(restaurant_id=restaurants[0], name="Synthetic ingredient", unit="grams", unit_cost=1).returning(Ingredient.id))
                c.execute(insert(Inventory).values(restaurant_id=restaurants[0], ingredient_id=ingredient, quantity_on_hand=10))
                c.execute(insert(Order).values(restaurant_id=restaurants[0], recorded_by_user_id=users[0], status="open"))
                yield dict(c=c, users=users, restaurants=restaurants)
            finally:
                outer.rollback()
                # Database rollback only; this is no claim about future service ownership.
                assert all_tables_empty(c)
                c.rollback()
    finally:
        engine.dispose()


def link(db, user_index=0, **changes):
    values = dict(user_id=db["users"][user_index], issuer="https://issuer.example/pool", subject=f"subject-{user_index}")
    values.update(changes)
    return dict(db["c"].execute(insert(UserIdentityLink).values(**values).returning(UserIdentityLink.__table__)).mappings().one())


def receipt(row, **changes):
    values = dict(link_id=row["id"], user_id=row["user_id"], issuer=row["issuer"], subject=row["subject"], command_ref=uuid4(), action="create", outcome="applied", expected_version=None, previous_version=None, resulting_version=1, previous_state=None, resulting_state="disabled", previous_user_is_active=True, resulting_user_is_active=True, operator_ref="synthetic-operator", approval_ref="synthetic-approval", reason="Reviewed synthetic persistence", request_fingerprint="a" * 64)
    values.update(changes)
    return values


def save_receipt(db, values):
    return dict(db["c"].execute(insert(UserIdentityEvent).values(**values).returning(UserIdentityEvent.__table__)).mappings().one())


def rejected(db, statement, sqlstate):
    with pytest.raises(DBAPIError) as error:
        with db["c"].begin_nested():
            db["c"].execute(statement)
    assert error.value.orig.sqlstate == sqlstate


def snapshot(db, tables):
    return {t.name: db["c"].execute(select(t).order_by(t.c.id)).mappings().all() for t in tables}


def test_migrated_schema_matches_model_metadata(db):
    context = MigrationContext.configure(db["c"], opts={"compare_type": True, "compare_server_default": True})
    assert compare_metadata(context, Base.metadata) == []


def test_link_defaults_database_clock_and_user_unchanged(db):
    before = snapshot(db, [User.__table__])
    start = db["c"].scalar(text("SELECT clock_timestamp()"))
    row = link(db)
    end = db["c"].scalar(text("SELECT clock_timestamp()"))
    assert row["state"] == "disabled" and row["lifecycle_version"] == 1
    for field in ("created_at", "updated_at"):
        assert row[field].utcoffset() is not None and start <= row[field] <= end
    assert snapshot(db, [User.__table__]) == before


@pytest.mark.parametrize("state", ["active", "disabled"])
def test_identity_and_user_global_uniqueness_includes_disabled(db, state):
    row = link(db, state=state)
    rejected(db, insert(UserIdentityLink).values(user_id=db["users"][2], issuer=row["issuer"], subject=row["subject"]), "23505")
    rejected(db, insert(UserIdentityLink).values(user_id=row["user_id"], issuer="another", subject="another"), "23505")


def test_exact_case_identity_is_distinct_across_restaurants(db):
    pairs = [("Issuer", "Subject"), ("issuer", "Subject"), ("Issuer", "subject"), ("ISSUER", "SUBJECT")]
    rows = [link(db, i, issuer=issuer, subject=subject) for i, (issuer, subject) in enumerate(pairs)]
    assert {(r["issuer"], r["subject"]) for r in rows} == set(pairs)


def test_maximum_multibyte_identity_fits_unique_and_snapshot_fk_indexes(db):
    # Distinct four-byte code points avoid depending on repetitive TOAST compression.
    issuer = "".join(chr(0x10000 + i) for i in range(512))
    subject = "".join(chr(0x11000 + i) for i in range(128))
    assert len(issuer.encode("utf-8")) == 2048 and len(subject.encode("utf-8")) == 512
    row = link(db, issuer=issuer, subject=subject)
    saved = save_receipt(db, receipt(row))
    assert saved["issuer"] == issuer and saved["subject"] == subject
    rejected(db, insert(UserIdentityLink).values(user_id=db["users"][2], issuer=issuer, subject=subject), "23505")


@pytest.mark.parametrize("field,value,state", [
    ("issuer", "", "23514"), ("issuer", " ", "23514"), ("issuer", "bad\tissuer", "23514"),
    ("subject", "", "23514"), ("subject", "\n", "23514"), ("subject", "bad subject", "23514"),
    ("issuer", "x" * 513, "22001"), ("subject", "x" * 129, "22001"),
    ("state", "pending", "23514"), ("lifecycle_version", 0, "23514"), ("lifecycle_version", -1, "23514"),
] + [(field, None, "23502") for field in ("user_id", "issuer", "subject", "state", "lifecycle_version", "created_at", "updated_at")])
def test_link_invalid_storage_values(db, field, value, state):
    values = dict(user_id=db["users"][0], issuer="issuer", subject="subject")
    values[field] = value
    rejected(db, insert(UserIdentityLink).values(**values), state)


def test_link_requires_existing_user(db):
    rejected(db, insert(UserIdentityLink).values(user_id=2147483647, issuer="issuer", subject="subject"), "23503")


@pytest.mark.parametrize("field,value", [("link_id", 2147483647), ("user_id", 2147483647), ("user_id", "other"), ("issuer", "different"), ("subject", "different")])
def test_event_snapshot_requires_exact_link_and_identity(db, field, value):
    row = link(db)
    if value == "other":
        value = db["users"][2]
    rejected(db, insert(UserIdentityEvent).values(**receipt(row, **{field: value})), "23503")


@pytest.mark.parametrize("change", ["delete_user", "delete_link", "user_id", "issuer", "subject", "id"])
def test_referenced_user_and_link_restrict_delete_and_identity_update(db, change):
    row = link(db)
    save_receipt(db, receipt(row))
    if change == "delete_user":
        statement = delete(User).where(User.id == row["user_id"])
    elif change == "delete_link":
        statement = delete(UserIdentityLink).where(UserIdentityLink.id == row["id"])
    else:
        value = db["users"][2] if change == "user_id" else 2147483647 if change == "id" else "changed"
        statement = update(UserIdentityLink).where(UserIdentityLink.id == row["id"]).values(**{change: value})
    rejected(db, statement, "23503")


def test_link_without_event_still_restricts_user_delete(db):
    row = link(db, 2)
    rejected(db, delete(User).where(User.id == row["user_id"]), "23503")


def transition(action, outcome="applied", previous_state="disabled", previous_user_is_active=True, **changes):
    values = dict(action=action, outcome=outcome, expected_version=4, previous_version=4,
                  resulting_version=5 if outcome == "applied" else 4,
                  previous_state=previous_state, resulting_state="active" if action == "activate" else "disabled",
                  previous_user_is_active=previous_user_is_active,
                  resulting_user_is_active=False if action == "offboard" else previous_user_is_active)
    values.update(changes)
    return values


VALID_SHAPES = [
    {}, dict(previous_user_is_active=False, resulting_user_is_active=False),
    dict(outcome="no_change", previous_version=4, resulting_version=4, previous_state="active", resulting_state="active"),
    dict(outcome="no_change", previous_version=4, resulting_version=4, previous_state="disabled", previous_user_is_active=False, resulting_user_is_active=False),
    transition("activate"), transition("disable", previous_state="active"),
    transition("disable", previous_state="active", previous_user_is_active=False),
    transition("offboard", previous_state="active"),
    transition("offboard", previous_state="active", previous_user_is_active=False),
    transition("offboard"), transition("activate", "no_change", "active"),
    transition("disable", "no_change"), transition("disable", "no_change", previous_user_is_active=False),
    transition("offboard", "no_change", previous_user_is_active=False),
]


@pytest.mark.parametrize("shape", VALID_SHAPES)
def test_valid_event_shapes_are_evidence_only_with_database_clock(db, shape):
    row = link(db)
    tables = [t for t in Base.metadata.sorted_tables if t.name != "user_identity_events"]
    before = snapshot(db, tables)
    start = db["c"].scalar(text("SELECT clock_timestamp()"))
    values = receipt(row, **shape)
    saved = save_receipt(db, values)
    end = db["c"].scalar(text("SELECT clock_timestamp()"))
    assert all(saved[field] == value for field, value in values.items())
    assert saved["occurred_at"].utcoffset() is not None and start <= saved["occurred_at"] <= end
    assert snapshot(db, tables) == before
    # Evidence snapshots do not implement state changes or observed-state checks.


def test_command_uuid_global_unique_including_no_change(db):
    first, second = link(db), link(db, 2)
    values = receipt(first, outcome="no_change", previous_version=1, previous_state="disabled")
    assert save_receipt(db, values)["command_ref"] == values["command_ref"]
    rejected(db, insert(UserIdentityEvent).values(**receipt(second, command_ref=values["command_ref"])), "23505")


@pytest.mark.parametrize("field,value,state", [
    ("issuer", "", "23514"), ("issuer", "bad issuer", "23514"), ("subject", "", "23514"), ("subject", "\t", "23514"),
    ("issuer", "x" * 513, "22001"), ("subject", "x" * 129, "22001"),
    ("request_fingerprint", "A" * 64, "23514"), ("request_fingerprint", "g" * 64, "23514"),
    ("request_fingerprint", "a" * 63, "23514"), ("request_fingerprint", "a" * 65, "22001"),
    ("action", "unknown", "23514"), ("outcome", "unknown", "23514"), ("resulting_state", "unknown", "23514"),
    ("resulting_version", 0, "23514"), ("resulting_version", -1, "23514"),
] + [(field, value, state) for field, limit in (("operator_ref", 255), ("approval_ref", 255), ("reason", 500))
     for value, state in (("", "23514"), (" \t\n", "23514"), ("x" * (limit + 1), "22001"))])
def test_event_invalid_storage_values(db, field, value, state):
    rejected(db, insert(UserIdentityEvent).values(**receipt(link(db), **{field: value})), state)


@pytest.mark.parametrize("field", ["link_id", "user_id", "issuer", "subject", "command_ref", "action", "outcome", "resulting_version", "resulting_state", "previous_user_is_active", "resulting_user_is_active", "operator_ref", "approval_ref", "reason", "request_fingerprint", "occurred_at"])
def test_event_required_fields_reject_null(db, field):
    rejected(db, insert(UserIdentityEvent).values(**receipt(link(db), **{field: None})), "23502")


def test_event_exact_audit_character_limits_and_lower_hex(db):
    values = receipt(link(db), operator_ref="o" * 255, approval_ref="p" * 255, reason="r" * 500, request_fingerprint="0123456789abcdef" * 4)
    saved = save_receipt(db, values)
    assert all(saved[field] == values[field] for field in ("operator_ref", "approval_ref", "reason", "request_fingerprint"))


INVALID_SHAPES = [
    dict(expected_version=1), dict(previous_version=1), dict(previous_state="disabled"),
    dict(resulting_version=2), dict(resulting_state="active"), dict(resulting_user_is_active=False),
    dict(outcome="no_change"), dict(outcome="no_change", previous_version=1),
    dict(outcome="no_change", previous_state="disabled"),
    dict(outcome="no_change", previous_version=0, previous_state="disabled"),
    dict(outcome="no_change", previous_version=1, previous_state="invalid"),
    dict(outcome="no_change", previous_version=1, previous_state="active"),
    dict(outcome="no_change", previous_version=1, previous_state="disabled", resulting_user_is_active=False),
    dict(action="activate"), transition("activate", previous_state=None),
    transition("activate", expected_version=None), transition("activate", previous_version=None),
    transition("activate", expected_version=0, previous_version=0, resulting_version=1),
    transition("activate", expected_version=3), transition("activate", resulting_version=6),
    transition("activate", previous_state="active"), transition("activate", previous_user_is_active=False),
    transition("activate", resulting_user_is_active=False),
    transition("disable"), transition("disable", previous_state="active", resulting_user_is_active=False),
    transition("offboard", resulting_user_is_active=True), transition("offboard", resulting_state="active"),
    transition("offboard", previous_user_is_active=False),
    transition("activate", "no_change"), transition("activate", "no_change", "active", False),
    transition("disable", "no_change", "active", resulting_state="active"),
    transition("offboard", "no_change"), transition("disable", "no_change", resulting_version=5),
    transition("disable", "no_change", resulting_user_is_active=False),
]


@pytest.mark.parametrize("shape", INVALID_SHAPES)
def test_event_lifecycle_checks_reject_malformed_shapes_and_sql_nulls(db, shape):
    rejected(db, insert(UserIdentityEvent).values(**receipt(link(db), **shape)), "23514")


def test_outer_transaction_rollback_removes_synthetic_records(db):
    # Fixture teardown checks all tables empty after rolling back this transaction.
    save_receipt(db, receipt(link(db)))
    assert db["c"].scalar(select(func.count()).select_from(UserIdentityLink)) == 1
    assert db["c"].scalar(select(func.count()).select_from(UserIdentityEvent)) == 1
    assert db["c"].scalar(select(func.count()).select_from(User)) == 4
    assert db["c"].scalar(select(func.count()).select_from(Restaurant)) == 2
