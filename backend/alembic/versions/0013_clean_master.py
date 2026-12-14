"""add videos.clean_master_ready (trustworthy clean final exists for quick overlay remove)

Revision ID: 0013_clean_master
Revises: 0012_music_enabled
Create Date: 2026-12-13

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0013_clean_master"
down_revision: Union[str, None] = "0012_music_enabled"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("videos", sa.Column("clean_master_ready", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("videos", "clean_master_ready")
