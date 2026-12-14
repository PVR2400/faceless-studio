"""add videos.music_enabled (per-render music on/off switch)

Revision ID: 0012_music_enabled
Revises: 0011_overlay_playlist
Create Date: 2026-12-13

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0012_music_enabled"
down_revision: Union[str, None] = "0011_overlay_playlist"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("videos", sa.Column("music_enabled", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("videos", "music_enabled")
