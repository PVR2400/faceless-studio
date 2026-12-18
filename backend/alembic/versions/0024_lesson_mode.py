"""lesson mode: videos.kind + videos.lesson, scenes.slide

Revision ID: 0024_lesson_mode
Revises: 0023_video_subtitles
Create Date: 2026-12-18

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0024_lesson_mode"
down_revision: Union[str, None] = "0023_video_subtitles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("videos", sa.Column("kind", sa.String(20), nullable=True))
    op.add_column("videos", sa.Column("lesson", sa.Text(), nullable=True))
    op.add_column("scenes", sa.Column("slide", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("scenes", "slide")
    op.drop_column("videos", "lesson")
    op.drop_column("videos", "kind")
