"""add videos.social_shots (JSON manifest of vertical social Part clips)

Revision ID: 0019_social_shots
Revises: 0018_jobs_video_nullable
Create Date: 2026-12-15

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0019_social_shots"
down_revision: Union[str, None] = "0018_jobs_video_nullable"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("videos", sa.Column("social_shots", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("videos", "social_shots")
