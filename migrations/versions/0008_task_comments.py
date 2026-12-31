"""create the table task_comments, with soft delete

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: Union[str, Sequence[str], None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def link(column, table, ondelete):
    return sa.ForeignKeyConstraint(
        [column], [f"{table}.id"], name=op.f(f"fk_task_comments_{column}"), ondelete=ondelete
    )


def moment(name):
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "task_comments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        # Empty = a normal comment, a time = deleted at that time.
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("created_by", sa.Integer()),
        sa.Column("updated_by", sa.Integer()),
        moment("created_at"),
        moment("updated_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_comments")),
        link("task_id", "tasks", "CASCADE"),
        link("created_by", "users", "SET NULL"),
        link("updated_by", "users", "SET NULL"),
    )
    op.create_index(op.f("ix_task_comments_task_id"), "task_comments", ["task_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("task_comments")
