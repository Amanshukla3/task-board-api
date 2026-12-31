"""task_shares.permission: VIEW = only look, EDIT = also change the task

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: Union[str, Sequence[str], None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

permission = sa.Enum("VIEW", "EDIT", name="share_permission")


def upgrade() -> None:
    """Upgrade schema."""
    permission.create(op.get_bind())
    # Until now everybody could only look, so the old rows become VIEW.
    op.add_column(
        "task_shares",
        sa.Column("permission", permission, server_default="VIEW", nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("task_shares", "permission")
    permission.drop(op.get_bind())
