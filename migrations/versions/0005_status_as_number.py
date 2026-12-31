"""store the status of a task as a number: 1 = TODO ... 5 = DONE

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-29

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: Union[str, Sequence[str], None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATUSES = ["TODO", "IN_PROGRESS", "DEV_COMPLETED", "IN_TESTING", "DONE"]


def upgrade() -> None:
    """Upgrade schema."""
    numbers = " ".join(f"WHEN '{name}' THEN {n}" for n, name in enumerate(STATUSES, start=1))
    op.execute("ALTER TABLE tasks ALTER COLUMN status DROP DEFAULT")
    op.execute(
        "ALTER TABLE tasks ALTER COLUMN status TYPE integer "
        f"USING CASE status {numbers} END"
    )
    op.execute("ALTER TABLE tasks ALTER COLUMN status SET DEFAULT 1")
    op.create_check_constraint(op.f("ck_tasks_status"), "tasks", "status BETWEEN 1 AND 5")
    op.execute("DROP TYPE task_status")


def downgrade() -> None:
    """Downgrade schema."""
    names = " ".join(f"WHEN {n} THEN '{name}'" for n, name in enumerate(STATUSES, start=1))
    allowed = ", ".join(f"'{name}'" for name in STATUSES)
    op.execute(f"CREATE TYPE task_status AS ENUM ({allowed})")
    op.drop_constraint(op.f("ck_tasks_status"), "tasks", type_="check")
    op.execute("ALTER TABLE tasks ALTER COLUMN status DROP DEFAULT")
    op.execute(
        "ALTER TABLE tasks ALTER COLUMN status TYPE task_status "
        f"USING CAST(CASE status {names} END AS task_status)"
    )
    op.execute("ALTER TABLE tasks ALTER COLUMN status SET DEFAULT 'TODO'")
