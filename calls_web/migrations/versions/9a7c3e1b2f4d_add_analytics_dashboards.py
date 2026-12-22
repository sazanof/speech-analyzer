"""add analytics dashboards

Revision ID: 9a7c3e1b2f4d
Revises: 8f4b2c1a9d7e
Create Date: 2026-12-21 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = '9a7c3e1b2f4d'
down_revision: Union[str, Sequence[str], None] = '8f4b2c1a9d7e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'analytics_dashboards',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('order', sa.Integer(), nullable=False),
        sa.Column('is_default', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_analytics_dashboards_user_id'),
        'analytics_dashboards',
        ['user_id'],
        unique=False,
    )
    op.create_table(
        'analytics_widgets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('dashboard_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('search_id', sa.Integer(), nullable=False),
        sa.Column('widget_type', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('title', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('period_preset', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('period_days', sa.Integer(), nullable=False),
        sa.Column('bucket', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('options', sa.JSON(), nullable=True),
        sa.Column('order', sa.Integer(), nullable=False),
        sa.Column('cols', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_analytics_widgets_dashboard_id'),
        'analytics_widgets',
        ['dashboard_id'],
        unique=False,
    )
    op.create_index(
        op.f('ix_analytics_widgets_search_id'),
        'analytics_widgets',
        ['search_id'],
        unique=False,
    )
    op.create_index(
        op.f('ix_analytics_widgets_user_id'),
        'analytics_widgets',
        ['user_id'],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_analytics_widgets_user_id'), table_name='analytics_widgets')
    op.drop_index(op.f('ix_analytics_widgets_search_id'), table_name='analytics_widgets')
    op.drop_index(op.f('ix_analytics_widgets_dashboard_id'), table_name='analytics_widgets')
    op.drop_table('analytics_widgets')
    op.drop_index(op.f('ix_analytics_dashboards_user_id'), table_name='analytics_dashboards')
    op.drop_table('analytics_dashboards')
