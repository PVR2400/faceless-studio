"""add jobs.progress (0-100, reported by render assembly)

Revision ID: 0017_job_progress
Revises: 0016_visual_beats
Create Date: 2026-12-14

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0017_job_progress"
down_revision: Union[str, None] = "0016_visual_beats"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("progress", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "progress")
