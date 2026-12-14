"""make jobs.video_id nullable (standalone jobs like shot splitting have no video)

Revision ID: 0018_jobs_video_nullable
Revises: 0017_job_progress
Create Date: 2026-12-14

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0018_jobs_video_nullable"
down_revision: Union[str, None] = "0017_job_progress"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("jobs", "video_id", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    op.alter_column("jobs", "video_id", existing_type=sa.Integer(), nullable=False)
