"""Add analysis priority for reanalysis

Revision ID: 9f4b2c7d1e83
Revises: f3c1d2e4a5b6
Create Date: 2026-12-14 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9f4b2c7d1e83'
down_revision: Union[str, Sequence[str], None] = 'f3c1d2e4a5b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'recordings',
        sa.Column('analysis_priority', sa.Integer(), nullable=False, server_default='0'),
    )
    op.add_column(
        'recordings',
        sa.Column('analysis_requested_at', sa.DateTime(), nullable=True),
    )
    op.create_index(
        op.f('ix_recordings_analysis_priority'),
        'recordings',
        ['analysis_priority'],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_recordings_analysis_priority'), table_name='recordings')
    op.drop_column('recordings', 'analysis_requested_at')
    op.drop_column('recordings', 'analysis_priority')
