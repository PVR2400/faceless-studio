"""add overlay (ad/promo) settings on channels + videos

Revision ID: 0010_overlay
Revises: 0009_channel_cta
Create Date: 2026-12-13

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010_overlay"
down_revision: Union[str, None] = "0009_channel_cta"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("channels", "videos"):
        op.add_column(table, sa.Column("overlay_type", sa.String(length=20), nullable=True))
        op.add_column(table, sa.Column("overlay_text", sa.Text(), nullable=True))
        op.add_column(table, sa.Column("overlay_image_url", sa.String(length=1024), nullable=True))
        op.add_column(table, sa.Column("overlay_position", sa.String(length=20), nullable=True))


def downgrade() -> None:
    for table in ("videos", "channels"):
        op.drop_column(table, "overlay_position")
        op.drop_column(table, "overlay_image_url")
        op.drop_column(table, "overlay_text")
        op.drop_column(table, "overlay_type")
