"""Cancellation mapping and PostgreSQL DDL inspection without database access."""

from datetime import datetime
from uuid import UUID

import pytest
from sqlalchemy import CheckConstraint, UniqueConstraint, inspect
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateTable

from app.models import Base, Order, OrderCancellation, User


def test_cancellation_is_exported_registered_and_has_no_relationships():
    configure_mappers()
    assert Base.metadata.tables["order_cancellations"] is OrderCancellation.__table__
    assert not inspect(OrderCancellation).relationships
    assert list(OrderCancellation.__table__.primary_key.columns.keys()) == ["id"]


def test_exact_fields_and_required_nullability():
    table = OrderCancellation.__table__
    assert list(table.c.keys()) == [
        "id", "restaurant_id", "order_id", "cancelled_by_user_id", "cancelled_at",
        "cancellation_reason", "idempotency_key", "request_fingerprint",
    ]
    assert all(not column.nullable for column in table.c)
    for name in ["id", "restaurant_id", "order_id", "cancelled_by_user_id"]:
        assert table.c[name].type.python_type is int
    assert table.c.cancellation_reason.type.length == 500
    assert table.c.request_fingerprint.type.length == 64


def test_cancellation_time_is_database_generated_aware_and_not_updated():
    column = OrderCancellation.__table__.c.cancelled_at
    assert column.type.python_type is datetime
    assert column.type.timezone is True
    assert str(column.server_default.arg) == "clock_timestamp()"
    assert column.default is None
    assert column.onupdate is column.server_onupdate is None


def test_retry_key_is_uuid_with_no_implicit_generation():
    column = OrderCancellation.__table__.c.idempotency_key
    assert column.type.python_type is UUID
    assert column.type.as_uuid is True
    assert column.default is column.server_default is None


def test_uniqueness_is_restaurant_scoped_not_global():
    constraints = {
        (c.name, tuple(c.columns.keys())) for c in OrderCancellation.__table__.constraints
        if isinstance(c, UniqueConstraint)
    }
    assert constraints == {
        ("uq_order_cancellations_restaurant_order", ("restaurant_id", "order_id")),
        ("uq_order_cancellations_restaurant_idempotency", ("restaurant_id", "idempotency_key")),
    }


def test_foreign_keys_enforce_same_restaurant_and_restrict_deletion():
    constraints = {
        (fk.name, tuple(e.parent.name for e in fk.elements),
         tuple(e.target_fullname for e in fk.elements), fk.ondelete, fk.onupdate)
        for fk in OrderCancellation.__table__.foreign_key_constraints
    }
    assert constraints == {
        (None, ("restaurant_id",), ("restaurants.id",), "RESTRICT", None),
        ("fk_order_cancellations_restaurant_order", ("restaurant_id", "order_id"),
         ("orders.restaurant_id", "orders.id"), "RESTRICT", None),
        ("fk_order_cancellations_restaurant_user", ("restaurant_id", "cancelled_by_user_id"),
         ("users.restaurant_id", "users.id"), "RESTRICT", None),
    }
    for parent in [Order.__table__, User.__table__]:
        assert any(isinstance(c, UniqueConstraint) and tuple(c.columns.keys()) == ("restaurant_id", "id")
                   for c in parent.constraints)
    # Resolve every target so missing registrations cannot hide behind string FKs.
    assert all(fk.column.table.metadata is Base.metadata for fk in OrderCancellation.__table__.foreign_keys)


def test_database_checks_reject_blank_reason_and_malformed_digest():
    assert {
        c.name: str(c.sqltext) for c in OrderCancellation.__table__.constraints
        if isinstance(c, CheckConstraint)
    } == {
        "ck_order_cancellations_reason": "cancellation_reason ~ '[^[:space:]]'",
        "ck_order_cancellations_fingerprint": "request_fingerprint ~ '^[0-9a-f]{64}$'",
    }


@pytest.mark.parametrize("fragment", [
    "id SERIAL NOT NULL", "PRIMARY KEY (id)",
    "cancelled_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL",
    "cancellation_reason VARCHAR(500) NOT NULL", "idempotency_key UUID NOT NULL",
    "request_fingerprint VARCHAR(64) NOT NULL",
    "FOREIGN KEY(restaurant_id, order_id) REFERENCES orders (restaurant_id, id) ON DELETE RESTRICT",
    "FOREIGN KEY(restaurant_id, cancelled_by_user_id) REFERENCES users (restaurant_id, id) ON DELETE RESTRICT",
])
def test_postgresql_ddl_contains_required_evidence_definition(fragment):
    ddl = str(CreateTable(OrderCancellation.__table__).compile(dialect=postgresql.dialect()))
    assert fragment in ddl
    assert "inventory_movements" not in ddl
    assert "inventory_operations" not in ddl
