"""create users and tasks

Revision ID: 0001
Revises:
Create Date: 2026-12-29

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def who_and_when():
    """The four columns that every table has."""
    return [
        sa.Column("created_by", sa.String(120)),
        sa.Column("updated_by", sa.String(120)),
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
    ]


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "role",
            sa.Enum("SUPER_ADMIN", "USER", name="user_role"),
            server_default="USER",
            nullable=False,
        ),
        *who_and_when(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lowercase")),
    )
    op.create_index("uq_users_name", "users", [sa.text("lower(name)")], unique=True)
    # At most one SUPER_ADMIN can ever exist.
    op.create_index(
        "uq_users_one_super_admin",
        "users",
        ["role"],
        unique=True,
        postgresql_where=sa.text("role = 'SUPER_ADMIN'"),
    )

    op.create_table(
        "tasks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "TODO",
                "IN_PROGRESS",
                "DEV_COMPLETED",
                "IN_TESTING",
                "DONE",
                name="task_status",
            ),
            server_default="TODO",
            nullable=False,
        ),
        sa.Column("assignee_id", sa.Integer()),
        *who_and_when(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tasks")),
        sa.ForeignKeyConstraint(
            ["assignee_id"],
            ["users.id"],
            name=op.f("fk_tasks_assignee_id"),
            ondelete="SET NULL",
        ),
    )
    op.create_index(op.f("ix_tasks_status"), "tasks", ["status"])
    op.create_index(op.f("ix_tasks_assignee_id"), "tasks", ["assignee_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("tasks")
    op.drop_table("users")
    # PostgreSQL keeps enum types when their table is dropped.
    op.execute("DROP TYPE task_status")
    op.execute("DROP TYPE user_role")
