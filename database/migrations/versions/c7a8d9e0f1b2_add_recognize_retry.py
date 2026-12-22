"""Add recognition retry fields

Revision ID: c7a8d9e0f1b2
Revises: 9f4b2c7d1e83
Create Date: 2026-12-15 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c7a8d9e0f1b2'
down_revision: Union[str, Sequence[str], None] = '9f4b2c7d1e83'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'recordings',
        sa.Column('recognize_attempts', sa.Integer(), nullable=False, server_default='0'),
    )
    op.add_column(
        'recordings',
        sa.Column('recognize_next_attempt_at', sa.DateTime(), nullable=True),
    )
    op.add_column(
        'recordings',
        sa.Column('recognize_error', sa.Text(), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('recordings', 'recognize_error')
    op.drop_column('recordings', 'recognize_next_attempt_at')
    op.drop_column('recordings', 'recognize_attempts')
