"""add outbound webhooks

Revision ID: c2d3e4f5a6b7
Revises: b1e2f3a4c5d6
Create Date: 2026-12-22 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'c2d3e4f5a6b7'
down_revision: Union[str, Sequence[str], None] = 'b1e2f3a4c5d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'webhook_subscriptions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('url', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('events', sa.JSON(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_webhook_subscriptions_user_id'),
        'webhook_subscriptions',
        ['user_id'],
        unique=True,
    )

    op.create_table(
        'webhook_deliveries',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('subscription_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('event_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('call_session_id', sa.Integer(), nullable=False),
        sa.Column('call_id', sa.Integer(), nullable=True),
        sa.Column('url', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.Column('status', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('max_attempts', sa.Integer(), nullable=False),
        sa.Column('next_attempt_at', sa.DateTime(), nullable=True),
        sa.Column('last_attempt_at', sa.DateTime(), nullable=True),
        sa.Column('delivered_at', sa.DateTime(), nullable=True),
        sa.Column('http_status', sa.Integer(), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('response_excerpt', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'subscription_id',
            'event_type',
            'call_session_id',
            name='uq_webhook_delivery',
        ),
    )
    op.create_index(
        op.f('ix_webhook_deliveries_subscription_id'),
        'webhook_deliveries',
        ['subscription_id'],
        unique=False,
    )
    op.create_index(
        op.f('ix_webhook_deliveries_user_id'),
        'webhook_deliveries',
        ['user_id'],
        unique=False,
    )
    op.create_index(
        op.f('ix_webhook_deliveries_event_type'),
        'webhook_deliveries',
        ['event_type'],
        unique=False,
    )
    op.create_index(
        op.f('ix_webhook_deliveries_call_session_id'),
        'webhook_deliveries',
        ['call_session_id'],
        unique=False,
    )
    op.create_index(
        op.f('ix_webhook_deliveries_call_id'),
        'webhook_deliveries',
        ['call_id'],
        unique=False,
    )
    op.create_index(
        op.f('ix_webhook_deliveries_status'),
        'webhook_deliveries',
        ['status'],
        unique=False,
    )
    op.create_index(
        op.f('ix_webhook_deliveries_next_attempt_at'),
        'webhook_deliveries',
        ['next_attempt_at'],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f('ix_webhook_deliveries_next_attempt_at'), table_name='webhook_deliveries'
    )
    op.drop_index(op.f('ix_webhook_deliveries_status'), table_name='webhook_deliveries')
    op.drop_index(op.f('ix_webhook_deliveries_call_id'), table_name='webhook_deliveries')
    op.drop_index(
        op.f('ix_webhook_deliveries_call_session_id'), table_name='webhook_deliveries'
    )
    op.drop_index(
        op.f('ix_webhook_deliveries_event_type'), table_name='webhook_deliveries'
    )
    op.drop_index(op.f('ix_webhook_deliveries_user_id'), table_name='webhook_deliveries')
    op.drop_index(
        op.f('ix_webhook_deliveries_subscription_id'), table_name='webhook_deliveries'
    )
    op.drop_table('webhook_deliveries')
    op.drop_index(
        op.f('ix_webhook_subscriptions_user_id'), table_name='webhook_subscriptions'
    )
    op.drop_table('webhook_subscriptions')
