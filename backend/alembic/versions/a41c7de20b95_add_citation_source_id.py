"""add citation source id

Revision ID: a41c7de20b95
Revises: 8072750ed51f
Create Date: 2026-12-30 19:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a41c7de20b95'
down_revision: Union[str, Sequence[str], None] = '8072750ed51f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Null for older citations: which [S1] marker they belong to was not saved.
    op.add_column('message_citations', sa.Column('source_id', sa.String(length=20), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('message_citations', 'source_id')
