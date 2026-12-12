"""add music_url (channels, videos) + videos.music_volume

Revision ID: 0005_music
Revises: 0004_channel_voice
Create Date: 2026-12-12

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005_music"
down_revision: Union[str, None] = "0004_channel_voice"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "channels", sa.Column("music_url", sa.String(length=1024), nullable=True)
    )
    op.add_column(
        "videos", sa.Column("music_url", sa.String(length=1024), nullable=True)
    )
    op.add_column(
        "videos", sa.Column("music_volume", sa.Float(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("videos", "music_volume")
    op.drop_column("videos", "music_url")
    op.drop_column("channels", "music_url")
