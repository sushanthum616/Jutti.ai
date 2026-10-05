"""Identity metadata contract without database or cloud access."""

from datetime import datetime
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateTable

from app.models import Base, UserIdentityEvent, UserIdentityLink


@pytest.mark.parametrize("model, name", [
    (UserIdentityLink, "user_identity_links"),
    (UserIdentityEvent, "user_identity_events"),
])
def test_exported_registration_and_schema_only_mapping(model, name):
    configure_mappers()
    assert Base.metadata.tables[name] is model.__table__
    assert not sa.inspect(model).relationships
    assert tuple(model.__table__.primary_key.columns.keys()) == ("id",)
    assert not model.__table__.indexes
    assert all(c.default is c.onupdate is c.server_onupdate is None for c in model.__table__.c)


def test_link_fields_and_global_reserved_identity_cardinality():
    table = UserIdentityLink.__table__
    assert list(table.c.keys()) == [
        "id", "user_id", "issuer", "subject", "state", "lifecycle_version",
        "created_at", "updated_at",
    ]
    assert all(not c.nullable for c in table.c)
    assert {(c.name, tuple(c.columns.keys())) for c in table.constraints
            if isinstance(c, sa.UniqueConstraint)} == {
        ("uq_user_identity_links_identity", ("issuer", "subject")),
        ("uq_user_identity_links_user", ("user_id",)),
        ("uq_user_identity_links_snapshot", ("id", "user_id", "issuer", "subject")),
    }
    fk, = table.foreign_key_constraints
    assert [(e.parent.name, e.target_fullname) for e in fk.elements] == [("user_id", "users.id")]
    assert fk.ondelete == "RESTRICT"
    assert str(table.c.state.server_default.arg) == "'disabled'"
    assert str(table.c.lifecycle_version.server_default.arg) == "1"


def test_event_fields_nullable_prior_state_and_explicit_command_uuid():
    table = UserIdentityEvent.__table__
    assert list(table.c.keys()) == [
        "id", "link_id", "user_id", "issuer", "subject", "command_ref", "action",
        "outcome", "expected_version", "previous_version", "resulting_version",
        "previous_state", "resulting_state", "previous_user_is_active",
        "resulting_user_is_active", "operator_ref", "approval_ref", "reason",
        "request_fingerprint", "occurred_at",
    ]
    assert {c.name for c in table.c if c.nullable} == {
        "expected_version", "previous_version", "previous_state",
    }
    assert table.c.command_ref.type.python_type is UUID
    assert table.c.command_ref.type.as_uuid is True
    assert table.c.command_ref.default is table.c.command_ref.server_default is None
    assert {(c.name, tuple(c.columns.keys())) for c in table.constraints
            if isinstance(c, sa.UniqueConstraint)} == {
        ("uq_user_identity_events_command", ("command_ref",)),
    }
    assert table.c.operator_ref.type.length == table.c.approval_ref.type.length == 255
    assert table.c.reason.type.length == 500
    assert table.c.request_fingerprint.type.length == 64


@pytest.mark.parametrize("model", [UserIdentityLink, UserIdentityEvent])
def test_exact_opaque_identity_types_and_checks(model):
    table = model.__table__
    assert table.c.issuer.type.length == 512
    assert table.c.subject.type.length == 128
    for name in ("issuer", "subject"):
        assert table.c[name].type.collation == "C"
        checks = [str(c.sqltext) for c in table.constraints if isinstance(c, sa.CheckConstraint)]
        assert f"length({name}) > 0 AND {name} !~ '[[:space:]]'" in checks
    for column in table.c:
        if column.name.endswith("version") or column.name in ("id", "user_id", "link_id"):
            assert column.type.python_type is int
        if column.name.endswith("state") or column.name in ("action", "outcome"):
            assert column.type.length == 16
        if column.name.endswith("user_is_active"):
            assert column.type.python_type is bool


@pytest.mark.parametrize("model, names", [
    (UserIdentityLink, ("created_at", "updated_at")),
    (UserIdentityEvent, ("occurred_at",)),
])
def test_database_clock_timestamps_without_automatic_update(model, names):
    for name in names:
        column = model.__table__.c[name]
        assert column.type.python_type is datetime
        assert column.type.timezone is True
        assert str(column.server_default.arg) == "clock_timestamp()"
        assert column.default is column.onupdate is column.server_onupdate is None
    assert {c.name for c in model.__table__.c if c.server_default is not None} == (
        {"created_at", "updated_at", "state", "lifecycle_version"}
        if model is UserIdentityLink else {"occurred_at"}
    )


def test_event_snapshot_fk_is_named_composite_and_restricts_mutation():
    fk, = UserIdentityEvent.__table__.foreign_key_constraints
    assert fk.name == "fk_user_identity_events_link_snapshot"
    assert tuple(e.parent.name for e in fk.elements) == ("link_id", "user_id", "issuer", "subject")
    assert tuple(e.target_fullname for e in fk.elements) == tuple(
        "user_identity_links." + n for n in ("id", "user_id", "issuer", "subject")
    )
    assert fk.ondelete == fk.onupdate == "RESTRICT"
    assert all(e.column.table is UserIdentityLink.__table__ for e in fk.elements)


def test_evidence_checks_cover_nonblank_audit_fingerprint_and_guard_nullable_history():
    checks = {c.name: str(c.sqltext) for c in UserIdentityEvent.__table__.constraints
              if isinstance(c, sa.CheckConstraint)}
    for field, suffix in (("operator_ref", "operator"), ("approval_ref", "approval"), ("reason", "reason")):
        assert checks["ck_user_identity_events_" + suffix] == f"{field} ~ '[^[:space:]]'"
    assert checks["ck_user_identity_events_fingerprint"] == "request_fingerprint ~ '^[0-9a-f]{64}$'"
    lifecycle = checks["ck_user_identity_events_lifecycle"]
    for field in ("expected_version", "previous_version", "previous_state"):
        assert field + " IS NULL" in lifecycle
        assert field + " IS NOT NULL" in lifecycle
    assert "resulting_version = previous_version + 1" in lifecycle
    assert "previous_state = 'active' OR previous_user_is_active = true" in lifecycle


@pytest.mark.parametrize("model", [UserIdentityLink, UserIdentityEvent])
def test_postgresql_ddl_retains_collation_timestamps_and_restrictions(model):
    ddl = str(CreateTable(model.__table__).compile(dialect=postgresql.dialect()))
    assert 'issuer VARCHAR(512) COLLATE "C" NOT NULL' in ddl
    assert 'subject VARCHAR(128) COLLATE "C" NOT NULL' in ddl
    assert 'TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL' in ddl
    assert 'ON DELETE RESTRICT' in ddl
    if model is UserIdentityEvent:
        assert 'command_ref UUID NOT NULL' in ddl
        assert 'ON UPDATE RESTRICT' in ddl
