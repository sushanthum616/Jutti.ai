"""Add revisioned threshold-update intent and immutable versioned evidence.

Revision ID: 54e79c2ab610
Revises: 9eaf31c8d742
Existing events become legacy v1 through an additive default, without UPDATE.
No executor or automatic policy mutation is introduced.
"""
from alembic import op
import sqlalchemy as sa

revision = "54e79c2ab610"
down_revision = "9eaf31c8d742"
branch_labels = None
depends_on = None

EXPECTED_POLICY = "(kind = 'initial_configuration' AND expected_threshold_id IS NULL AND expected_revision IS NULL) OR (kind = 'threshold_update' AND expected_threshold_id IS NOT NULL AND expected_revision IS NOT NULL AND expected_threshold_id > 0 AND expected_revision > 0)"
SNAPSHOT_OUTCOME = "(evidence_version = 1 AND previous_revision IS NULL AND new_revision IS NULL AND ((outcome = 'created' AND previous_quantity IS NULL AND previous_unit IS NULL) OR (outcome = 'unchanged' AND previous_quantity IS NOT NULL AND previous_unit IS NOT NULL AND previous_quantity = new_quantity AND previous_unit = new_unit))) OR (evidence_version = 2 AND ((outcome = 'created' AND previous_quantity IS NULL AND previous_unit IS NULL AND previous_revision IS NULL AND new_revision IS NOT NULL AND new_revision = 1) OR (outcome = 'unchanged' AND previous_quantity IS NOT NULL AND previous_unit IS NOT NULL AND previous_revision IS NOT NULL AND new_revision IS NOT NULL AND previous_revision > 0 AND new_revision = previous_revision AND previous_quantity = new_quantity AND previous_unit = new_unit) OR (outcome = 'updated' AND previous_quantity IS NOT NULL AND previous_unit IS NOT NULL AND previous_revision IS NOT NULL AND new_revision IS NOT NULL AND previous_revision > 0 AND new_revision::bigint = previous_revision::bigint + 1 AND previous_quantity <> new_quantity AND previous_unit = new_unit)))"
LEGACY_SNAPSHOT = (
    "(outcome = 'created' AND previous_quantity IS NULL AND previous_unit IS NULL) "
    "OR (outcome = 'unchanged' AND previous_quantity IS NOT NULL AND previous_unit "
    "IS NOT NULL AND previous_quantity = new_quantity AND previous_unit = new_unit)"
)

INSERT_GUARD = """
CREATE FUNCTION public.validate_threshold_configuration_event() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    command_row public.inventory_threshold_commands%ROWTYPE;
BEGIN
    SELECT * INTO command_row FROM public.inventory_threshold_commands
    WHERE id = NEW.command_id AND restaurant_id = NEW.restaurant_id
      AND recorded_by_user_id = NEW.recorded_by_user_id
      AND requested_ingredient_id = NEW.ingredient_id;
    IF NOT FOUND THEN
        -- Reject unvalidated references now: READ COMMITTED FK checks may see
        -- a newer snapshot than this lookup. Preserve the FK-style safe code.
        RAISE EXCEPTION 'Threshold command evidence parent is unavailable'
            USING ERRCODE = '23503', CONSTRAINT = 'fk_threshold_events_command_snapshot';
    END IF;
    PERFORM 1 FROM public.inventory_thresholds
    WHERE id = NEW.threshold_id AND restaurant_id = NEW.restaurant_id
      AND ingredient_id = NEW.ingredient_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Threshold policy evidence parent is unavailable'
            USING ERRCODE = '23503', CONSTRAINT = 'fk_threshold_events_scope_policy';
    END IF;
    IF NEW.evidence_version IS DISTINCT FROM 2
       OR NEW.new_quantity IS DISTINCT FROM command_row.threshold_quantity
       OR NEW.new_unit IS DISTINCT FROM command_row.unit
       OR (command_row.kind = 'initial_configuration'
           AND NEW.outcome NOT IN ('created', 'unchanged'))
       OR (command_row.kind = 'threshold_update'
           AND (NEW.outcome NOT IN ('updated', 'unchanged')
                OR NEW.threshold_id IS DISTINCT FROM command_row.expected_threshold_id
                OR NEW.previous_revision IS DISTINCT FROM command_row.expected_revision))
    THEN
        RAISE EXCEPTION 'Threshold command evidence is inconsistent'
            USING ERRCODE = '23514', CONSTRAINT = 'ck_threshold_events_command_evidence';
    END IF;
    RETURN NEW;
END;
$$
"""


def upgrade() -> None:
    op.add_column("inventory_thresholds", sa.Column("revision", sa.Integer(), nullable=False, server_default=sa.text("1")))
    op.create_check_constraint("ck_inventory_thresholds_revision_positive", "inventory_thresholds", "revision > 0")
    op.add_column("inventory_threshold_commands", sa.Column("expected_threshold_id", sa.Integer(), nullable=True))
    op.add_column("inventory_threshold_commands", sa.Column("expected_revision", sa.Integer(), nullable=True))
    op.drop_constraint("ck_threshold_commands_kind", "inventory_threshold_commands", type_="check")
    op.create_check_constraint("ck_threshold_commands_kind", "inventory_threshold_commands", "kind IN ('initial_configuration', 'threshold_update')")
    op.create_check_constraint("ck_threshold_commands_expected_policy", "inventory_threshold_commands", EXPECTED_POLICY)
    # PostgreSQL supplies 1 for all existing immutable rows; no UPDATE/backfill.
    op.add_column("inventory_threshold_configuration_events", sa.Column("evidence_version", sa.Integer(), nullable=False, server_default=sa.text("1")))
    op.alter_column("inventory_threshold_configuration_events", "evidence_version", server_default=sa.text("2"), existing_type=sa.Integer(), existing_nullable=False)
    op.add_column("inventory_threshold_configuration_events", sa.Column("previous_revision", sa.Integer(), nullable=True))
    op.add_column("inventory_threshold_configuration_events", sa.Column("new_revision", sa.Integer(), nullable=True))
    op.drop_constraint("ck_threshold_events_outcome", "inventory_threshold_configuration_events", type_="check")
    op.drop_constraint("ck_threshold_events_snapshot_outcome", "inventory_threshold_configuration_events", type_="check")
    op.create_check_constraint("ck_threshold_events_outcome", "inventory_threshold_configuration_events", "outcome IN ('created', 'unchanged', 'updated')")
    op.create_check_constraint("ck_threshold_events_snapshot_outcome", "inventory_threshold_configuration_events", SNAPSHOT_OUTCOME)
    op.execute(INSERT_GUARD)
    op.execute(
        "CREATE TRIGGER trg_threshold_events_insert_guard BEFORE INSERT ON "
        "inventory_threshold_configuration_events FOR EACH ROW EXECUTE FUNCTION "
        "public.validate_threshold_configuration_event()"
    )


def downgrade() -> None:
    # Lock before checking so a concurrent command/event/revision cannot race removal.
    op.execute("LOCK TABLE inventory_threshold_commands, inventory_threshold_configuration_events, inventory_thresholds IN ACCESS EXCLUSIVE MODE")
    op.execute("""
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM inventory_threshold_commands WHERE kind = 'threshold_update')
       OR EXISTS (SELECT 1 FROM inventory_threshold_configuration_events WHERE evidence_version = 2)
       OR EXISTS (SELECT 1 FROM inventory_thresholds WHERE revision <> 1)
    THEN
        RAISE EXCEPTION 'Threshold update evidence prevents downgrade' USING ERRCODE = '55000';
    END IF;
END;
$$
""")
    op.execute("DROP TRIGGER trg_threshold_events_insert_guard ON inventory_threshold_configuration_events")
    op.execute("DROP FUNCTION public.validate_threshold_configuration_event()")
    op.drop_constraint("ck_threshold_events_snapshot_outcome", "inventory_threshold_configuration_events", type_="check")
    op.drop_constraint("ck_threshold_events_outcome", "inventory_threshold_configuration_events", type_="check")
    op.create_check_constraint("ck_threshold_events_outcome", "inventory_threshold_configuration_events", "outcome IN ('created', 'unchanged')")
    op.create_check_constraint("ck_threshold_events_snapshot_outcome", "inventory_threshold_configuration_events", LEGACY_SNAPSHOT)
    op.drop_column("inventory_threshold_configuration_events", "new_revision")
    op.drop_column("inventory_threshold_configuration_events", "previous_revision")
    op.drop_column("inventory_threshold_configuration_events", "evidence_version")
    op.drop_constraint("ck_threshold_commands_expected_policy", "inventory_threshold_commands", type_="check")
    op.drop_constraint("ck_threshold_commands_kind", "inventory_threshold_commands", type_="check")
    op.create_check_constraint("ck_threshold_commands_kind", "inventory_threshold_commands", "kind = 'initial_configuration'")
    op.drop_column("inventory_threshold_commands", "expected_revision")
    op.drop_column("inventory_threshold_commands", "expected_threshold_id")
    op.drop_constraint("ck_inventory_thresholds_revision_positive", "inventory_thresholds", type_="check")
    op.drop_column("inventory_thresholds", "revision")
