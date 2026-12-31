"""create the table task_shares: who may look at a task of someone else

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: Union[str, Sequence[str], None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def link(column, table, ondelete):
    return sa.ForeignKeyConstraint(
        [column], [f"{table}.id"], name=op.f(f"fk_task_shares_{column}"), ondelete=ondelete
    )


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "task_shares",
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Integer()),
        sa.Column("updated_by", sa.Integer()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        # Both together are the key, so a task is shared only once with the same person.
        sa.PrimaryKeyConstraint("task_id", "user_id", name=op.f("pk_task_shares")),
        link("task_id", "tasks", "CASCADE"),
        link("user_id", "users", "CASCADE"),
        link("created_by", "users", "SET NULL"),
        link("updated_by", "users", "SET NULL"),
    )
    op.create_index(op.f("ix_task_shares_user_id"), "task_shares", ["user_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("task_shares")
