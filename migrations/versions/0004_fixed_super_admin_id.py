"""the SUPER_ADMIN always has the fixed id 1

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-29

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Id 1 and the role SUPER_ADMIN always belong together.
    op.create_check_constraint(
        op.f("ck_users_super_admin_id"), "users", "(role = 'SUPER_ADMIN') = (id = 1)"
    )
    # Mark number 1 as used, so in a new database the first normal user gets 2.
    op.execute("SELECT setval('users_id_seq', last_value) FROM users_id_seq")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("ck_users_super_admin_id"), "users", type_="check")
