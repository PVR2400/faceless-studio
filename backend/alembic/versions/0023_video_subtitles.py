"""add videos.subtitles_url (script-aligned SRT written at render)

Revision ID: 0023_video_subtitles
Revises: 0022_publication_publish_at
Create Date: 2026-12-17

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0023_video_subtitles"
down_revision: Union[str, None] = "0022_publication_publish_at"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("videos", sa.Column("subtitles_url", sa.String(1024), nullable=True))


def downgrade() -> None:
    op.drop_column("videos", "subtitles_url")
