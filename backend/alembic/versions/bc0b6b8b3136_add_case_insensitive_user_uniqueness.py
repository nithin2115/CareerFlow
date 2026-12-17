
"""add case insensitive user uniqueness

Revision ID: bc0b6b8b3136
Revises: 438fd9276240
"""

from typing import Sequence, Union

from alembic import op


revision: str = "bc0b6b8b3136"
down_revision: Union[str, Sequence[str], None] = "438fd9276240"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Case-insensitive email uniqueness
    op.execute(
        """
        CREATE UNIQUE INDEX uq_users_email_lower
        ON users (LOWER(email))
        """
    )

    # Case-insensitive username uniqueness
    op.execute(
        """
        CREATE UNIQUE INDEX uq_users_username_lower
        ON users (LOWER(username))
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP INDEX IF EXISTS uq_users_username_lower"
    )

    op.execute(
        "DROP INDEX IF EXISTS uq_users_email_lower"
    )
