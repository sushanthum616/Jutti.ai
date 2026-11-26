"""Takeaway demo loader checks; DB checks need RESTROPILOT_TEST_DATABASE_URL (see SEEDING.md)."""

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app import seed_takeaway
from app.models import Restaurant


def test_date_shift_is_whole_weeks_and_keeps_saturday():
    days = seed_takeaway.shift_days()
    assert days % 7 == 0
    assert seed_takeaway.SOURCE_END.weekday() == seed_takeaway.DISPLAY_END.weekday() == 5


def test_display_end_can_move_by_whole_weeks_only():
    from datetime import date

    assert seed_takeaway.shift_days(date(2026, 12, 12)) == seed_takeaway.shift_days() + 7
    with pytest.raises(ValueError, match="must be a Saturday"):
        seed_takeaway.shift_days(date(2026, 12, 4))


def test_main_refuses_non_local_database(monkeypatch, capsys):
    import app.core.database as database

    remote = create_engine("postgresql+psycopg://user:pw@db.example.com/restropilot")
    monkeypatch.setattr(database, "engine", remote)
    assert seed_takeaway.main([]) == 1
    assert "only local PostgreSQL" in capsys.readouterr().out


@pytest.fixture
def session():
    database_url = os.environ.get("RESTROPILOT_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Requires a migrated, isolated PostgreSQL seed-test database.")
    url = make_url(database_url)
    if (
        url.get_backend_name() != "postgresql"
        or url.host not in {"localhost", "127.0.0.1", "::1"}
        or not (url.database or "").startswith("restropilot_seed_test_")
    ):
        pytest.fail("Refusing to test outside a local restropilot_seed_test_* database.", pytrace=False)
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
                    yield s
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_load_refuses_when_a_table_already_has_rows(session):
    with session.begin():
        session.add(Restaurant(name="Existing", currency="USD", timezone="UTC"))
        session.flush()
        with pytest.raises(RuntimeError, match="restaurants is not empty"):
            seed_takeaway.load(session)
