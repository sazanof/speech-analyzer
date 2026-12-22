"""add analytics widget rows

Revision ID: b1e2f3a4c5d6
Revises: 9a7c3e1b2f4d
Create Date: 2026-12-21 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b1e2f3a4c5d6'
down_revision: Union[str, Sequence[str], None] = '9a7c3e1b2f4d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'analytics_widgets',
        sa.Column('rows', sa.Integer(), nullable=False, server_default='9'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('analytics_widgets', 'rows')
