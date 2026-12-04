"""Verification mapping checks: no live database required."""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.models.base import Base
from app.models.restaurant_verification import RestaurantVerificationRequestRecord, RestaurantVerificationReview


def test_registration_defaults_and_no_existing_relationships():
    request = RestaurantVerificationRequestRecord.__table__
    review = RestaurantVerificationReview.__table__
    for table in (request, review):
        assert Base.metadata.tables[table.name] is table
        assert not table.indexes
        assert all(c.default is c.onupdate is c.server_onupdate is None for c in table.c)
        assert table.c.issuer.type.collation == table.c.subject.type.collation == "C"
        assert table.c.issuer.type.length == 512 and table.c.subject.type.length == 128
        assert all(len(c.name) <= 63 for c in table.constraints if c.name)
    assert str(request.c.id.server_default.arg) == "gen_random_uuid()"
    assert str(request.c.state.server_default.arg) == "'pending_review'"
    assert str(request.c.version.server_default.arg) == "1"
    assert {c.name for c in request.c if c.nullable} == {"reviewed_at"}
    assert not any(c.nullable for c in review.c)
    for table, field in ((request, "submitted_at"), (review, "occurred_at")):
        assert table.c[field].type.timezone is True
        assert str(table.c[field].server_default.arg) == "clock_timestamp()"


def test_single_identity_application_and_snapshot_cardinality():
    table = RestaurantVerificationRequestRecord.__table__
    uniques = {tuple(c.columns.keys()) for c in table.constraints if isinstance(c, sa.UniqueConstraint)}
    assert uniques == {("command_ref",), ("issuer", "subject"),
                       ("id", "issuer", "subject", "submission_fingerprint")}
    checks = {str(c.sqltext) for c in table.constraints if isinstance(c, sa.CheckConstraint)}
    assert "length(issuer) > 0 AND issuer !~ '[[:space:]]'" in checks
    assert "length(subject) > 0 AND subject !~ '[[:space:]]'" in checks
    assert any("version = 1 AND reviewed_at IS NULL" in s and
               "version = 2 AND reviewed_at IS NOT NULL" in s for s in checks)


def test_review_has_one_snapshot_bound_decision_and_strict_fk():
    table = RestaurantVerificationReview.__table__
    uniques = {tuple(c.columns.keys()) for c in table.constraints if isinstance(c, sa.UniqueConstraint)}
    assert uniques == {("command_ref",), ("request_id",)}
    fk, = table.foreign_key_constraints
    assert tuple(c.parent.name for c in fk.elements) == (
        "request_id", "issuer", "subject", "submission_fingerprint")
    assert tuple(c.target_fullname for c in fk.elements) == tuple(
        "restaurant_verification_requests." + n
        for n in ("id", "issuer", "subject", "submission_fingerprint"))
    assert fk.ondelete == fk.onupdate == "RESTRICT"
    checks = {str(c.sqltext) for c in table.constraints if isinstance(c, sa.CheckConstraint)}
    assert "expected_version = 1" in checks and "resulting_version = 2" in checks
    assert "review_fingerprint ~ '^[0-9a-f]{64}$'" in checks
    assert "submission_fingerprint ~ '^[0-9a-f]{64}$'" in checks
    for field in ("reviewer_ref", "business_evidence_ref", "authority_evidence_ref", "reason"):
        assert f"{field} ~ '[^[:space:]]'" in checks


def test_postgres_ddl_uses_native_uuid_and_aware_clocks():
    for model in (RestaurantVerificationRequestRecord, RestaurantVerificationReview):
        ddl = str(CreateTable(model.__table__).compile(dialect=postgresql.dialect()))
        assert "command_ref UUID NOT NULL" in ddl
        assert 'issuer VARCHAR(512) COLLATE "C" NOT NULL' in ddl
        assert "TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL" in ddl
    assert "ON DELETE RESTRICT ON UPDATE RESTRICT" in ddl
