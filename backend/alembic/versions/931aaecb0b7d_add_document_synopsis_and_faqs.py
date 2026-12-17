"""add document synopsis and faqs

Revision ID: 931aaecb0b7d
Revises: e361177c0951
Create Date: 2026-12-17 10:45:44.326920

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '931aaecb0b7d'
down_revision: Union[str, Sequence[str], None] = 'e361177c0951'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('documents', sa.Column('synopsis', sa.Text(), nullable=True))
    op.add_column(
        'documents',
        sa.Column('faqs', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.execute("UPDATE documents SET synopsis = '' WHERE synopsis IS NULL")
    op.execute("UPDATE documents SET faqs = '[]'::jsonb WHERE faqs IS NULL")
    op.alter_column('documents', 'synopsis', existing_type=sa.Text(), nullable=False)
    op.alter_column(
        'documents',
        'faqs',
        existing_type=postgresql.JSONB(astext_type=sa.Text()),
        nullable=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('documents', 'faqs')
    op.drop_column('documents', 'synopsis')
