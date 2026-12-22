"""Add terms (canonical phrases and ASR aliases)

Revision ID: f3c1d2e4a5b6
Revises: 846b3bdb7ab0
Create Date: 2026-12-13 00:00:00.000000

"""
from typing import Sequence, Union

import sqlmodel
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3c1d2e4a5b6'
down_revision: Union[str, Sequence[str], None] = '846b3bdb7ab0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'terms',
        sa.Column('created', sa.DateTime(), nullable=False),
        sa.Column('updated', sa.DateTime(), nullable=False),
        sa.Column('canonical', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('aliases', sa.JSON(), nullable=True),
        sa.Column('description', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('auto_match', sa.Boolean(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_terms_canonical'), 'terms', ['canonical'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_terms_canonical'), table_name='terms')
    op.drop_table('terms')
