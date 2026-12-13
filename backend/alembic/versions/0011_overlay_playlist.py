"""add overlay_playlist (JSON) on channels + videos

Revision ID: 0011_overlay_playlist
Revises: 0010_overlay
Create Date: 2026-12-13

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011_overlay_playlist"
down_revision: Union[str, None] = "0010_overlay"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("channels", sa.Column("overlay_playlist", sa.Text(), nullable=True))
    op.add_column("videos", sa.Column("overlay_playlist", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("videos", "overlay_playlist")
    op.drop_column("channels", "overlay_playlist")
