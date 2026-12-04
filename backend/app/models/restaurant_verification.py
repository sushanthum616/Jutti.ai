"""Verification storage foundation.

The owned service controls immutable claims and append-only review writes.
These tables do not make evidence tamper-proof or grant restaurant access.
"""
import sqlalchemy as sa
from sqlalchemy.orm import mapped_column

from app.models.base import Base


class RestaurantVerificationRequestRecord(Base):
    __tablename__ = "restaurant_verification_requests"
    __table_args__ = (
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

    id = mapped_column(sa.Uuid(as_uuid=True), nullable=False, primary_key=True, server_default=sa.text("gen_random_uuid()"))
    command_ref = mapped_column(sa.Uuid(as_uuid=True), nullable=False)
    issuer = mapped_column(sa.String(512, collation="C"), nullable=False)
    subject = mapped_column(sa.String(128, collation="C"), nullable=False)
    submission_fingerprint = mapped_column(sa.String(64), nullable=False)
    restaurant_name = mapped_column(sa.String(150), nullable=False)
    restaurant_address = mapped_column(sa.String(500), nullable=False)
    contact_name = mapped_column(sa.String(150), nullable=False)
    contact_email = mapped_column(sa.String(254), nullable=False)
    relationship = mapped_column(sa.String(300), nullable=False)
    state = mapped_column(sa.String(40), nullable=False, server_default=sa.text("'pending_review'"))
    version = mapped_column(sa.Integer(), nullable=False, server_default=sa.text("1"))
    submitted_at = mapped_column(sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()"))
    reviewed_at = mapped_column(sa.DateTime(timezone=True), nullable=True)


class RestaurantVerificationReview(Base):
    __tablename__ = "restaurant_verification_reviews"
    __table_args__ = (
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

    id = mapped_column(sa.Integer(), nullable=False, primary_key=True)
    command_ref = mapped_column(sa.Uuid(as_uuid=True), nullable=False)
    request_id = mapped_column(sa.Uuid(as_uuid=True), nullable=False)
    issuer = mapped_column(sa.String(512, collation="C"), nullable=False)
    subject = mapped_column(sa.String(128, collation="C"), nullable=False)
    submission_fingerprint = mapped_column(sa.String(64), nullable=False)
    expected_version = mapped_column(sa.Integer(), nullable=False)
    resulting_version = mapped_column(sa.Integer(), nullable=False)
    decision = mapped_column(sa.String(40), nullable=False)
    reviewer_ref = mapped_column(sa.String(255), nullable=False)
    business_evidence_ref = mapped_column(sa.String(255), nullable=False)
    authority_evidence_ref = mapped_column(sa.String(255), nullable=False)
    reason = mapped_column(sa.String(500), nullable=False)
    review_fingerprint = mapped_column(sa.String(64), nullable=False)
    occurred_at = mapped_column(sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()"))
