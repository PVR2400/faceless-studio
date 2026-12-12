"""add channel watermark + style-reference fields

Revision ID: 0006_watermark_style
Revises: 0005_music
Create Date: 2026-12-12

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006_watermark_style"
down_revision: Union[str, None] = "0005_music"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "channels", sa.Column("watermark_text", sa.String(length=255), nullable=True)
    )
    op.add_column(
        "channels", sa.Column("watermark_type", sa.String(length=20), nullable=True)
    )
    op.add_column(
        "channels", sa.Column("style_transcript", sa.Text(), nullable=True)
    )
    op.add_column(
        "channels", sa.Column("style_image_url", sa.String(length=1024), nullable=True)
    )
    op.add_column(
        "channels", sa.Column("style_image_desc", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("channels", "style_image_desc")
    op.drop_column("channels", "style_image_url")
    op.drop_column("channels", "style_transcript")
    op.drop_column("channels", "watermark_type")
    op.drop_column("channels", "watermark_text")
