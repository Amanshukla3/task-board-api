"""keep deleted tasks in the table, marked with deleted_at

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-29

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("tasks", sa.Column("deleted_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    """Downgrade schema. Tasks that were deleted become normal tasks again."""
    op.drop_column("tasks", "deleted_at")
