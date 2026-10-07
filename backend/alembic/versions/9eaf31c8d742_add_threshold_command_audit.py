"""Add immutable threshold command bindings and successful audit evidence.

Revision ID: 9eaf31c8d742
Revises: 66026180a7bf

No business row changes or backfill. Row triggers reject normal UPDATE/DELETE;
privileged administrators and TRUNCATE are outside this enforcement boundary.
"""
from alembic import op
from sqlalchemy import (
    CheckConstraint, Column, DateTime, ForeignKeyConstraint, Integer, Numeric,
    PrimaryKeyConstraint, String, UniqueConstraint, Uuid, func,
)

revision = "9eaf31c8d742"
down_revision = "66026180a7bf"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_inventory_thresholds_scope_id",
        "inventory_thresholds",
        ["restaurant_id", "ingredient_id", "id"],
    )
    op.create_table(
        "inventory_threshold_commands",
        Column("id", Integer(), nullable=False),
        Column("restaurant_id", Integer(), nullable=False),
        Column("recorded_by_user_id", Integer(), nullable=False),
        Column("requested_ingredient_id", Integer(), nullable=False),
        Column("idempotency_key", Uuid(as_uuid=True), nullable=False),
        Column("request_fingerprint", String(64), nullable=False),
        Column("version", Integer(), nullable=False),
        Column("kind", String(32), nullable=False),
        Column("threshold_quantity", Numeric(12, 4), nullable=False),
        Column("unit", String(50), nullable=False),
        Column("registered_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        PrimaryKeyConstraint("id"),
        ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="RESTRICT"),
        UniqueConstraint(
            "restaurant_id",
            "idempotency_key",
            name="uq_threshold_commands_scope_key",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            "recorded_by_user_id",
            "requested_ingredient_id",
            name="uq_threshold_commands_scope_snapshot",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "recorded_by_user_id"],
            ["users.restaurant_id", "users.id"],
            name="fk_threshold_commands_scope_user",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "requested_ingredient_id > 0",
            name="ck_threshold_commands_ingredient_positive",
        ),
        CheckConstraint("version = 1", name="ck_threshold_commands_version"),
        CheckConstraint("kind = 'initial_configuration'", name="ck_threshold_commands_kind"),
        CheckConstraint(
            "request_fingerprint ~ '^[0-9a-f]{64}$'",
            name="ck_threshold_commands_fingerprint",
        ),
        CheckConstraint(
            "threshold_quantity >= 0 AND threshold_quantity < 100000000",
            name="ck_threshold_commands_quantity_range",
        ),
        CheckConstraint("unit ~ '[^[:space:]]'", name="ck_threshold_commands_unit"),
    )
    op.create_table(
        "inventory_threshold_configuration_events",
        Column("id", Integer(), nullable=False),
        Column("restaurant_id", Integer(), nullable=False),
        Column("command_id", Integer(), nullable=False),
        Column("recorded_by_user_id", Integer(), nullable=False),
        Column("ingredient_id", Integer(), nullable=False),
        Column("threshold_id", Integer(), nullable=False),
        Column("previous_quantity", Numeric(12, 4), nullable=True),
        Column("previous_unit", String(50), nullable=True),
        Column("new_quantity", Numeric(12, 4), nullable=False),
        Column("new_unit", String(50), nullable=False),
        Column("outcome", String(16), nullable=False),
        Column("configured_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        PrimaryKeyConstraint("id"),
        ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="RESTRICT"),
        UniqueConstraint("command_id", name="uq_threshold_events_command"),
        ForeignKeyConstraint(
            ["restaurant_id", "command_id", "recorded_by_user_id", "ingredient_id"],
            [
                "inventory_threshold_commands.restaurant_id",
                "inventory_threshold_commands.id",
                "inventory_threshold_commands.recorded_by_user_id",
                "inventory_threshold_commands.requested_ingredient_id",
            ],
            name="fk_threshold_events_command_snapshot",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id", "threshold_id"],
            [
                "inventory_thresholds.restaurant_id",
                "inventory_thresholds.ingredient_id",
                "inventory_thresholds.id",
            ],
            name="fk_threshold_events_scope_policy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "ingredient_id"],
            ["ingredients.restaurant_id", "ingredients.id"],
            name="fk_threshold_events_scope_ingredient",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "recorded_by_user_id"],
            ["users.restaurant_id", "users.id"],
            name="fk_threshold_events_scope_user",
            ondelete="RESTRICT",
        ),
        CheckConstraint("outcome IN ('created', 'unchanged')", name="ck_threshold_events_outcome"),
        CheckConstraint(
            "new_quantity >= 0 AND new_quantity < 100000000",
            name="ck_threshold_events_new_quantity_range",
        ),
        CheckConstraint(
            "previous_quantity IS NULL OR (previous_quantity >= 0 AND previous_quantity < "
            "100000000)",
            name="ck_threshold_events_previous_quantity_range",
        ),
        CheckConstraint("new_unit ~ '[^[:space:]]'", name="ck_threshold_events_new_unit"),
        CheckConstraint(
            "previous_unit IS NULL OR previous_unit ~ '[^[:space:]]'",
            name="ck_threshold_events_previous_unit",
        ),
        CheckConstraint(
            "(outcome = 'created' AND previous_quantity IS NULL AND previous_unit IS NULL) "
            "OR (outcome = 'unchanged' AND previous_quantity IS NOT NULL AND previous_unit "
            "IS NOT NULL AND previous_quantity = new_quantity AND previous_unit = new_unit)",
            name="ck_threshold_events_snapshot_outcome",
        ),
    )
    op.execute("""
CREATE FUNCTION public.reject_threshold_evidence_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Threshold evidence is immutable' USING ERRCODE = '55000';
END;
$$
""")
    op.execute(
        "CREATE TRIGGER trg_threshold_commands_immutable BEFORE UPDATE OR DELETE ON "
        "inventory_threshold_commands FOR EACH ROW EXECUTE FUNCTION "
        "public.reject_threshold_evidence_mutation()",
    )
    op.execute(
        "CREATE TRIGGER trg_threshold_events_immutable BEFORE UPDATE OR DELETE ON "
        "inventory_threshold_configuration_events FOR EACH ROW EXECUTE FUNCTION "
        "public.reject_threshold_evidence_mutation()",
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER trg_threshold_events_immutable ON inventory_threshold_configuration_events",
    )
    op.execute("DROP TRIGGER trg_threshold_commands_immutable ON inventory_threshold_commands")
    op.drop_table("inventory_threshold_configuration_events")
    op.drop_table("inventory_threshold_commands")
    op.execute("DROP FUNCTION public.reject_threshold_evidence_mutation()")
    op.drop_constraint("uq_inventory_thresholds_scope_id", "inventory_thresholds", type_="unique")
