"""Offline identity migration parity; never opens a database connection."""

from io import StringIO
from pathlib import Path
import re

import sqlalchemy as sa
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations, ops
from alembic.script import ScriptDirectory
from sqlalchemy.dialects import postgresql

from app.models import UserIdentityEvent, UserIdentityLink

BACKEND = Path(__file__).resolve().parents[1]
REVISION = "b73e96a4812f"
PARENT = "aa0c724df803"


def scripts():
    return ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini")))


def capture(direction, monkeypatch):
    output = StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output},
    )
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


def signature(table):
    dialect = postgresql.dialect()
    return {
        "columns": [
            (c.name, str(c.type.compile(dialect=dialect)), c.nullable,
             str(c.server_default.arg) if c.server_default is not None else None,
             c.default, c.onupdate, c.server_onupdate)
            for c in table.columns
        ],
        "primary_key": tuple(table.primary_key.columns.keys()),
        "unique": {
            (c.name, tuple(c.columns.keys())) for c in table.constraints
            if isinstance(c, sa.UniqueConstraint)
        },
        "checks": {
            (c.name, str(c.sqltext)) for c in table.constraints
            if isinstance(c, sa.CheckConstraint)
        },
        "foreign_keys": {
            (c.name, tuple(e.parent.name for e in c.elements),
             tuple(e.target_fullname for e in c.elements), c.ondelete, c.onupdate)
            for c in table.foreign_key_constraints
        },
    }


def test_single_linear_head_preserves_existing_history():
    script = scripts()
    assert script.get_heads() == ["c82d9f1a640e"]
    assert script.get_revision("c82d9f1a640e").down_revision == "54e79c2ab610"
    assert script.get_revision("54e79c2ab610").down_revision == "9eaf31c8d742"
    assert script.get_revision("9eaf31c8d742").down_revision == "66026180a7bf"
    assert script.get_revision("66026180a7bf").down_revision == REVISION
    revision = script.get_revision(REVISION)
    assert revision.down_revision == PARENT
    assert revision.dependencies is None
    assert revision.branch_labels == set()
    assert [r.revision for r in script.walk_revisions()] == [
        "c82d9f1a640e", "54e79c2ab610", "9eaf31c8d742", "66026180a7bf", REVISION, PARENT, "0278b1d6bd85", "21719c1643d3",
    ]


def test_upgrade_only_creates_link_then_evidence_without_existing_table_changes(monkeypatch):
    captured, sql = capture("upgrade", monkeypatch)
    assert len(captured) == 2
    assert all(isinstance(operation, ops.CreateTableOp) for operation in captured)
    assert [operation.table_name for operation in captured] == [
        "user_identity_links", "user_identity_events",
    ]
    statements = [s.strip() for s in sql.split(";") if s.strip()]
    assert len(statements) == 2
    assert all(s.startswith("CREATE TABLE user_identity_") for s in statements)
    assert re.search(r"(?im)^\s*(?:ALTER TABLE|UPDATE|INSERT INTO|DELETE FROM|CREATE TRIGGER|GRANT)\b", sql) is None


def test_migration_frozen_columns_constraints_defaults_match_models(monkeypatch):
    captured, _ = capture("upgrade", monkeypatch)
    for operation, model in zip(captured, (UserIdentityLink, UserIdentityEvent), strict=True):
        table = operation.to_table()
        assert signature(table) == signature(model.__table__)
        assert not table.indexes
        assert table.c.issuer.type.collation == table.c.subject.type.collation == "C"
    assert captured[1].to_table().c.command_ref.type.as_uuid is True


def test_downgrade_drops_evidence_before_link_only(monkeypatch):
    captured, sql = capture("downgrade", monkeypatch)
    assert len(captured) == 2
    assert all(isinstance(operation, ops.DropTableOp) for operation in captured)
    assert [operation.table_name for operation in captured] == [
        "user_identity_events", "user_identity_links",
    ]
    assert [s.strip() for s in sql.split(";") if s.strip()] == [
        "DROP TABLE user_identity_events", "DROP TABLE user_identity_links",
    ]
