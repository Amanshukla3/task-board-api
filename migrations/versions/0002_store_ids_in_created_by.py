"""store the user's id instead of the name in created_by and updated_by

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-29

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = [
    (table, column)
    for table in ("tasks", "users")
    for column in ("created_by", "updated_by")
]


def upgrade() -> None:
    """Upgrade schema."""
    for table, column in COLUMNS:
        # First replace each name with its id (still as text), then change the type.
        # A name that belongs to nobody any more becomes empty.
        op.execute(
            f"UPDATE {table} AS row SET {column} = "
            f"(SELECT CAST(p.id AS varchar) FROM users AS p WHERE p.name = row.{column}) "
            f"WHERE row.{column} IS NOT NULL"
        )
        op.execute(
            f"ALTER TABLE {table} ALTER COLUMN {column} TYPE integer "
            f"USING CAST({column} AS integer)"
        )
        op.create_foreign_key(
            op.f(f"fk_{table}_{column}"),
            table,
            "users",
            [column],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    """Downgrade schema."""
    for table, column in COLUMNS:
        op.drop_constraint(op.f(f"fk_{table}_{column}"), table, type_="foreignkey")
        op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} TYPE varchar(120)")
        op.execute(
            f"UPDATE {table} AS row SET {column} = "
            f"(SELECT p.name FROM users AS p WHERE CAST(p.id AS varchar) = row.{column}) "
            f"WHERE row.{column} IS NOT NULL"
        )
