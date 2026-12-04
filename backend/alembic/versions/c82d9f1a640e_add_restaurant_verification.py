"""Add restaurant verification requests and review evidence.

Revision ID: c82d9f1a640e
Revises: 54e79c2ab610
No provisioning, existing-table mutation, triggers, or authorization grants.
"""
from alembic import op
import sqlalchemy as sa

revision = "c82d9f1a640e"
down_revision = "54e79c2ab610"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "restaurant_verification_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("command_ref", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("issuer", sa.String(512, collation="C"), nullable=False),
        sa.Column("subject", sa.String(128, collation="C"), nullable=False),
        sa.Column("submission_fingerprint", sa.String(64), nullable=False),
        sa.Column("restaurant_name", sa.String(150), nullable=False),
        sa.Column("restaurant_address", sa.String(500), nullable=False),
        sa.Column("contact_name", sa.String(150), nullable=False),
        sa.Column("contact_email", sa.String(254), nullable=False),
        sa.Column("relationship", sa.String(300), nullable=False),
        sa.Column("state", sa.String(40), nullable=False, server_default=sa.text("'pending_review'")),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("command_ref", name="uq_verification_requests_command"),
        sa.UniqueConstraint("issuer", "subject", name="uq_verification_requests_identity"),
        sa.UniqueConstraint("id", "issuer", "subject", "submission_fingerprint", name="uq_verification_requests_snapshot"),
        sa.CheckConstraint("length(issuer) > 0 AND issuer !~ '[[:space:]]'", name="ck_verification_requests_issuer"),
        sa.CheckConstraint("length(subject) > 0 AND subject !~ '[[:space:]]'", name="ck_verification_requests_subject"),
        sa.CheckConstraint("restaurant_name ~ '[^[:space:]]'", name="ck_verification_requests_restaurant_name"),
        sa.CheckConstraint("restaurant_address ~ '[^[:space:]]'", name="ck_verification_requests_restaurant_address"),
        sa.CheckConstraint("contact_name ~ '[^[:space:]]'", name="ck_verification_requests_contact_name"),
        sa.CheckConstraint("contact_email ~ '[^[:space:]]'", name="ck_verification_requests_contact_email"),
        sa.CheckConstraint("relationship ~ '[^[:space:]]'", name="ck_verification_requests_relationship"),
        sa.CheckConstraint("submission_fingerprint ~ '^[0-9a-f]{64}$'", name="ck_verification_requests_fingerprint"),
        sa.CheckConstraint("state IN ('pending_review', 'verified_pending_provisioning', 'rejected')", name="ck_verification_requests_state"),
        sa.CheckConstraint("(state = 'pending_review' AND version = 1 AND reviewed_at IS NULL) OR (state IN ('verified_pending_provisioning', 'rejected') AND version = 2 AND reviewed_at IS NOT NULL)", name="ck_verification_requests_lifecycle"),
    )
    op.create_table(
        "restaurant_verification_reviews",
        sa.Column("id", sa.Integer(), nullable=False, primary_key=True),
        sa.Column("command_ref", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("request_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("issuer", sa.String(512, collation="C"), nullable=False),
        sa.Column("subject", sa.String(128, collation="C"), nullable=False),
        sa.Column("submission_fingerprint", sa.String(64), nullable=False),
        sa.Column("expected_version", sa.Integer(), nullable=False),
        sa.Column("resulting_version", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(40), nullable=False),
        sa.Column("reviewer_ref", sa.String(255), nullable=False),
        sa.Column("business_evidence_ref", sa.String(255), nullable=False),
        sa.Column("authority_evidence_ref", sa.String(255), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("review_fingerprint", sa.String(64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")),
        sa.UniqueConstraint("command_ref", name="uq_verification_reviews_command"),
        sa.UniqueConstraint("request_id", name="uq_verification_reviews_request"),
        sa.ForeignKeyConstraint(["request_id", "issuer", "subject", "submission_fingerprint"], ["restaurant_verification_requests.id", "restaurant_verification_requests.issuer", "restaurant_verification_requests.subject", "restaurant_verification_requests.submission_fingerprint"], name="fk_verification_reviews_request_snapshot", ondelete="RESTRICT", onupdate="RESTRICT"),
        sa.CheckConstraint("length(issuer) > 0 AND issuer !~ '[[:space:]]'", name="ck_verification_reviews_issuer"),
        sa.CheckConstraint("length(subject) > 0 AND subject !~ '[[:space:]]'", name="ck_verification_reviews_subject"),
        sa.CheckConstraint("reviewer_ref ~ '[^[:space:]]'", name="ck_verification_reviews_reviewer_ref"),
        sa.CheckConstraint("business_evidence_ref ~ '[^[:space:]]'", name="ck_verification_reviews_business_evidence_ref"),
        sa.CheckConstraint("authority_evidence_ref ~ '[^[:space:]]'", name="ck_verification_reviews_authority_evidence_ref"),
        sa.CheckConstraint("reason ~ '[^[:space:]]'", name="ck_verification_reviews_reason"),
        sa.CheckConstraint("submission_fingerprint ~ '^[0-9a-f]{64}$'", name="ck_verification_reviews_submission_fingerprint"),
        sa.CheckConstraint("review_fingerprint ~ '^[0-9a-f]{64}$'", name="ck_verification_reviews_review_fingerprint"),
        sa.CheckConstraint("expected_version = 1", name="ck_verification_reviews_expected_version"),
        sa.CheckConstraint("resulting_version = 2", name="ck_verification_reviews_resulting_version"),
        sa.CheckConstraint("decision IN ('verified_pending_provisioning', 'rejected')", name="ck_verification_reviews_decision"),
    )


def downgrade() -> None:
    # Lock before checking so concurrent writes cannot race history removal.
    op.execute("LOCK TABLE restaurant_verification_requests, restaurant_verification_reviews IN ACCESS EXCLUSIVE MODE")
    op.execute("""
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM restaurant_verification_requests)
       OR EXISTS (SELECT 1 FROM restaurant_verification_reviews)
    THEN
        RAISE EXCEPTION 'Restaurant verification history prevents downgrade'
            USING ERRCODE = '55000';
    END IF;
END;
$$
""")
    op.drop_table("restaurant_verification_reviews")
    op.drop_table("restaurant_verification_requests")
