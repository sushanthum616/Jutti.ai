"""Add inventory stock operations and movements.

Revision ID: 0278b1d6bd85
Revises: 21719c1643d3

Schema only: preserve existing balances and orders; do not backfill movements.
Downgrade removes stock history and requires a separate retention decision.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0278b1d6bd85"
down_revision: Union[str, Sequence[str], None] = "21719c1643d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add supporting keys before the dependent stock tables."""
    op.create_unique_constraint('uq_users_restaurant_id_id', 'users', ['restaurant_id', 'id'])
    op.create_unique_constraint('uq_orders_restaurant_id_id', 'orders', ['restaurant_id', 'id'])
    op.create_unique_constraint('uq_ingredients_restaurant_id_id', 'ingredients', ['restaurant_id', 'id'])
    op.create_table('inventory_operations',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('restaurant_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=32), nullable=False),
        sa.Column('idempotency_key', sa.Uuid(), nullable=False),
        sa.Column('request_fingerprint', sa.String(length=64), nullable=False),
        sa.Column('recorded_by_user_id', sa.Integer(), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=True),
        sa.Column('reverses_operation_id', sa.Integer(), nullable=True),
        sa.Column('reason', sa.String(length=500), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("(kind = 'order_consumption' AND order_id IS NOT NULL) OR kind = 'reversal' OR (kind NOT IN ('order_consumption', 'reversal') AND order_id IS NULL)", name='ck_inventory_operations_order_reference'),
        sa.CheckConstraint("(kind = 'reversal' AND reverses_operation_id IS NOT NULL) OR (kind <> 'reversal' AND reverses_operation_id IS NULL)", name='ck_inventory_operations_reversal_reference'),
        sa.CheckConstraint("kind IN ('opening', 'receipt', 'adjustment', 'waste', 'order_consumption', 'reversal')", name='ck_inventory_operations_kind'),
        sa.CheckConstraint("reason ~ '[^[:space:]]'", name='ck_inventory_operations_reason'),
        sa.CheckConstraint("request_fingerprint ~ '^[0-9a-f]{64}$'", name='ck_inventory_operations_fingerprint'),
        sa.CheckConstraint('reverses_operation_id IS NULL OR reverses_operation_id <> id', name='ck_inventory_operations_not_self_reversal'),
        sa.ForeignKeyConstraint(['restaurant_id', 'order_id'], ['orders.restaurant_id', 'orders.id'], name='fk_inventory_operations_restaurant_order', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['restaurant_id', 'recorded_by_user_id'], ['users.restaurant_id', 'users.id'], name='fk_inventory_operations_restaurant_user', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['restaurant_id', 'reverses_operation_id'], ['inventory_operations.restaurant_id', 'inventory_operations.id'], name='fk_inventory_operations_restaurant_reversal', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('restaurant_id', 'id', name='uq_inventory_operations_restaurant_id_id'),
        sa.UniqueConstraint('restaurant_id', 'idempotency_key', name='uq_inventory_operations_restaurant_idempotency'),
        sa.UniqueConstraint('restaurant_id', 'reverses_operation_id', name='uq_inventory_operations_restaurant_reversal')
    )
    op.create_index('uq_inventory_operations_order_consumption', 'inventory_operations', ['restaurant_id', 'order_id'], unique=True, postgresql_where=sa.text("kind = 'order_consumption'"))
    op.create_table('inventory_movements',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('restaurant_id', sa.Integer(), nullable=False),
        sa.Column('operation_id', sa.Integer(), nullable=False),
        sa.Column('ingredient_id', sa.Integer(), nullable=False),
        sa.Column('quantity_delta', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('unit', sa.String(length=50), nullable=False),
        sa.Column('is_opening', sa.Boolean(), nullable=False),
        sa.CheckConstraint("unit ~ '[^[:space:]]'", name='ck_inventory_movements_unit'),
        sa.CheckConstraint('(is_opening AND quantity_delta >= 0) OR (NOT is_opening AND quantity_delta <> 0)', name='ck_inventory_movements_opening_delta'),
        sa.CheckConstraint('quantity_delta > -100000000 AND quantity_delta < 100000000', name='ck_inventory_movements_delta_range'),
        sa.ForeignKeyConstraint(['restaurant_id', 'ingredient_id'], ['ingredients.restaurant_id', 'ingredients.id'], name='fk_inventory_movements_restaurant_ingredient', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['restaurant_id', 'ingredient_id'], ['inventory.restaurant_id', 'inventory.ingredient_id'], name='fk_inventory_movements_restaurant_inventory', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['restaurant_id', 'operation_id'], ['inventory_operations.restaurant_id', 'inventory_operations.id'], name='fk_inventory_movements_restaurant_operation', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('restaurant_id', 'operation_id', 'ingredient_id', name='uq_inventory_movements_operation_ingredient')
    )
    op.create_index('uq_inventory_movements_opening', 'inventory_movements', ['restaurant_id', 'ingredient_id'], unique=True, postgresql_where=sa.text('is_opening'))


def downgrade() -> None:
    """Remove stock tables before supporting keys; this discards stock history."""
    op.drop_index('uq_inventory_movements_opening', table_name='inventory_movements', postgresql_where=sa.text('is_opening'))
    op.drop_table('inventory_movements')
    op.drop_index('uq_inventory_operations_order_consumption', table_name='inventory_operations', postgresql_where=sa.text("kind = 'order_consumption'"))
    op.drop_table('inventory_operations')
    op.drop_constraint('uq_ingredients_restaurant_id_id', 'ingredients', type_='unique')
    op.drop_constraint('uq_orders_restaurant_id_id', 'orders', type_='unique')
    op.drop_constraint('uq_users_restaurant_id_id', 'users', type_='unique')
