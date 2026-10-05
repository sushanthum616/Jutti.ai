"""Add user identity linkage and lifecycle evidence schema.

Revision ID: b73e96a4812f
Revises: aa0c724df803

No existing-table DML, triggers or grants. Downgrade discards identity linkage
and lifecycle evidence and requires an explicit retention decision.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b73e96a4812f"
down_revision: Union[str, Sequence[str], None] = "aa0c724df803"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_identity_links",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("issuer", sa.String(512, collation="C"), nullable=False),
        sa.Column("subject", sa.String(128, collation="C"), nullable=False),
        sa.Column("state", sa.String(16), server_default=sa.text("'disabled'"), nullable=False),
        sa.Column("lifecycle_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.UniqueConstraint("issuer", "subject", name="uq_user_identity_links_identity"),
        sa.UniqueConstraint("user_id", name="uq_user_identity_links_user"),
        sa.UniqueConstraint(
            "id",
            "user_id",
            "issuer",
            "subject",
            name="uq_user_identity_links_snapshot",
        ),
        sa.CheckConstraint(
            "length(issuer) > 0 AND issuer !~ '[[:space:]]'",
            name="ck_user_identity_links_issuer",
        ),
        sa.CheckConstraint(
            "length(subject) > 0 AND subject !~ '[[:space:]]'",
            name="ck_user_identity_links_subject",
        ),
        sa.CheckConstraint("state IN ('active', 'disabled')", name="ck_user_identity_links_state"),
        sa.CheckConstraint("lifecycle_version > 0", name="ck_user_identity_links_version"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "user_identity_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("link_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("issuer", sa.String(512, collation="C"), nullable=False),
        sa.Column("subject", sa.String(128, collation="C"), nullable=False),
        sa.Column("command_ref", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("expected_version", sa.Integer(), nullable=True),
        sa.Column("previous_version", sa.Integer(), nullable=True),
        sa.Column("resulting_version", sa.Integer(), nullable=False),
        sa.Column("previous_state", sa.String(16), nullable=True),
        sa.Column("resulting_state", sa.String(16), nullable=False),
        sa.Column("previous_user_is_active", sa.Boolean(), nullable=False),
        sa.Column("resulting_user_is_active", sa.Boolean(), nullable=False),
        sa.Column("operator_ref", sa.String(255), nullable=False),
        sa.Column("approval_ref", sa.String(255), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.UniqueConstraint("command_ref", name="uq_user_identity_events_command"),
        sa.ForeignKeyConstraint(
            ["link_id", "user_id", "issuer", "subject"],
            [
                "user_identity_links.id",
                "user_identity_links.user_id",
                "user_identity_links.issuer",
                "user_identity_links.subject",
            ],
            name="fk_user_identity_events_link_snapshot",
            ondelete="RESTRICT",
            onupdate="RESTRICT",
        ),
        sa.CheckConstraint(
            "length(issuer) > 0 AND issuer !~ '[[:space:]]'",
            name="ck_user_identity_events_issuer",
        ),
        sa.CheckConstraint(
            "length(subject) > 0 AND subject !~ '[[:space:]]'",
            name="ck_user_identity_events_subject",
        ),
        sa.CheckConstraint(
            "action IN ('create', 'activate', 'disable', 'offboard')",
            name="ck_user_identity_events_action",
        ),
        sa.CheckConstraint(
            "outcome IN ('applied', 'no_change')",
            name="ck_user_identity_events_outcome",
        ),
        sa.CheckConstraint(
            "resulting_version > 0",
            name="ck_user_identity_events_resulting_version",
        ),
        sa.CheckConstraint(
            "resulting_state IN ('active', 'disabled')",
            name="ck_user_identity_events_resulting_state",
        ),
        sa.CheckConstraint(
            "operator_ref ~ '[^[:space:]]'",
            name="ck_user_identity_events_operator",
        ),
        sa.CheckConstraint(
            "approval_ref ~ '[^[:space:]]'",
            name="ck_user_identity_events_approval",
        ),
        sa.CheckConstraint("reason ~ '[^[:space:]]'", name="ck_user_identity_events_reason"),
        sa.CheckConstraint(
            "request_fingerprint ~ '^[0-9a-f]{64}$'",
            name="ck_user_identity_events_fingerprint",
        ),
        sa.CheckConstraint(
            "(action = 'create' AND expected_version IS NULL AND outcome = 'applied' AND "
            "previous_version IS NULL AND previous_state IS NULL AND resulting_version = 1 AND "
            "resulting_state = 'disabled' AND resulting_user_is_active = "
            "previous_user_is_active) OR (action = 'create' AND expected_version IS NULL AND "
            "outcome = 'no_change' AND previous_version IS NOT NULL AND previous_version > 0 "
            "AND previous_state IS NOT NULL AND previous_state IN ('active', 'disabled') AND "
            "resulting_version = previous_version AND resulting_state = previous_state AND "
            "resulting_user_is_active = previous_user_is_active) OR (action IN ('activate', "
            "'disable', 'offboard') AND expected_version IS NOT NULL AND expected_version > 0 "
            "AND previous_version IS NOT NULL AND previous_version > 0 AND previous_state IS "
            "NOT NULL AND previous_state IN ('active', 'disabled') AND expected_version = "
            "previous_version AND ((outcome = 'applied' AND resulting_version = "
            "previous_version + 1 AND ((action = 'activate' AND previous_state = 'disabled' "
            "AND resulting_state = 'active' AND previous_user_is_active = true AND "
            "resulting_user_is_active = true) OR (action = 'disable' AND previous_state = "
            "'active' AND resulting_state = 'disabled' AND resulting_user_is_active = "
            "previous_user_is_active) OR (action = 'offboard' AND resulting_state = 'disabled' "
            "AND resulting_user_is_active = false AND (previous_state = 'active' OR "
            "previous_user_is_active = true)))) OR (outcome = 'no_change' AND "
            "resulting_version = previous_version AND resulting_state = previous_state AND "
            "resulting_user_is_active = previous_user_is_active AND ((action = 'activate' AND "
            "resulting_state = 'active' AND resulting_user_is_active = true) OR (action = "
            "'disable' AND resulting_state = 'disabled') OR (action = 'offboard' AND "
            "resulting_state = 'disabled' AND resulting_user_is_active = false)))))",
            name="ck_user_identity_events_lifecycle",
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("user_identity_events")
    op.drop_table("user_identity_links")
