
"""add ats feedback status constraint

Revision ID: 438fd9276240
Revises: c4a9a8607aae
"""

from typing import Sequence, Union

from alembic import op


# Revision identifiers.
revision: str = "438fd9276240"
down_revision: Union[str, Sequence[str], None] = "c4a9a8607aae"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add ATS AI feedback status constraint."""

    op.create_check_constraint(
        constraint_name="ck_resume_ats_ai_feedback_status",
        table_name="resume_ats_analyses",
        condition=(
            "ai_feedback_status IN "
            "('pending', 'completed', 'failed')"
        ),
    )


def downgrade() -> None:
    """Remove ATS AI feedback status constraint."""

    op.drop_constraint(
        constraint_name="ck_resume_ats_ai_feedback_status",
        table_name="resume_ats_analyses",
        type_="check",
    )
