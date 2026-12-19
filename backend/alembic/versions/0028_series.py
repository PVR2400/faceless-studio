"""web series: series table + videos.series_id / videos.episode_no

Revision ID: 0028_series
Revises: 0027_video_defaults
Create Date: 2026-12-19

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0028_series"
down_revision: Union[str, None] = "0027_video_defaults"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "series",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("channel_id", sa.Integer(), sa.ForeignKey("channels.id"), nullable=False),
        sa.Column("title", sa.String(300), nullable=False, server_default="New series"),
        sa.Column("language", sa.String(10), nullable=False, server_default="te-IN"),
        sa.Column("genres", sa.String(300), nullable=False, server_default=""),
        sa.Column("idea", sa.Text(), nullable=True),
        sa.Column("episode_minutes", sa.Integer(), nullable=False, server_default="18"),
        sa.Column("status", sa.String(20), nullable=False, server_default="planning"),
        sa.Column("bible", sa.Text(), nullable=True),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )
    op.add_column("videos", sa.Column("series_id", sa.Integer(), sa.ForeignKey("series.id"), nullable=True))
    op.add_column("videos", sa.Column("episode_no", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("videos", "episode_no")
    op.drop_column("videos", "series_id")
    op.drop_table("series")
