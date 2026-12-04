"""Capture frozen additive DDL without opening a database."""
from io import StringIO
from pathlib import Path
import re

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations, ops
from alembic.script import ScriptDirectory

from app.models.restaurant_verification import RestaurantVerificationRequestRecord, RestaurantVerificationReview
from test_user_identity_migration import signature

BACKEND = Path(__file__).resolve().parents[1]
REVISION = "c82d9f1a640e"


def scripts():
    return ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini")))


def capture(direction, monkeypatch):
    output = StringIO()
    context = MigrationContext.configure(dialect_name="postgresql",
        opts={"as_sql": True, "output_buffer": output})
    captured = []
    original = Operations.invoke

    def record(self, operation):
        captured.append(operation)
        return original(self, operation)

    with monkeypatch.context() as patch:
        patch.setattr(Operations, "invoke", record)
        with Operations.context(context):
            getattr(scripts().get_revision(REVISION).module, direction)()
    return captured, output.getvalue()


def test_single_linear_head():
    script = scripts()
    assert script.get_heads() == [REVISION]
    revision = script.get_revision(REVISION)
    assert revision.down_revision == "54e79c2ab610"
    assert revision.dependencies is None
    assert revision.branch_labels == set()


def test_frozen_new_tables_match_models_and_touch_no_existing_data(monkeypatch):
    captured, sql = capture("upgrade", monkeypatch)
    assert len(captured) == 2
    assert all(isinstance(o, ops.CreateTableOp) for o in captured)
    assert [o.table_name for o in captured] == [
        "restaurant_verification_requests", "restaurant_verification_reviews"]
    for operation, model in zip(captured,
            (RestaurantVerificationRequestRecord, RestaurantVerificationReview), strict=True):
        assert signature(operation.to_table()) == signature(model.__table__)
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    assert len(statements) == 2
    assert all(s.startswith("CREATE TABLE restaurant_verification_") for s in statements)
    assert re.search(r"(?im)^\s*(ALTER|UPDATE|INSERT|DELETE|CREATE TRIGGER|CREATE EXTENSION|GRANT)\b", sql) is None


def test_downgrade_guards_durable_history_then_drops_review_before_snapshot(monkeypatch):
    captured, sql = capture("downgrade", monkeypatch)
    assert len(captured) == 4
    assert all(isinstance(o, ops.ExecuteSQLOp) for o in captured[:2])
    assert all(isinstance(o, ops.DropTableOp) for o in captured[2:])
    assert [o.table_name for o in captured[2:]] == [
        "restaurant_verification_reviews", "restaurant_verification_requests"]
    assert sql.index("LOCK TABLE restaurant_verification_requests, restaurant_verification_reviews IN ACCESS EXCLUSIVE MODE") < sql.index("IF EXISTS")
    assert "IF EXISTS (SELECT 1 FROM restaurant_verification_requests)" in sql
    assert "OR EXISTS (SELECT 1 FROM restaurant_verification_reviews)" in sql
    assert "USING ERRCODE = '55000'" in sql
    assert sql.index("USING ERRCODE") < sql.index("DROP TABLE restaurant_verification_reviews")
    assert sql.index("DROP TABLE restaurant_verification_reviews") < sql.index("DROP TABLE restaurant_verification_requests")


def test_downgrade_uses_valid_postgresql_dollar_quote_pairs(monkeypatch):
    _, sql = capture("downgrade", monkeypatch)
    assert "DO $$" in sql and "END;\n$$" in sql
    assert sql.count("$$") == 2
