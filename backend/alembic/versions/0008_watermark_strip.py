"""add channels.strip_watermark_pct (bottom-crop % removing provider watermarks)

Revision ID: 0008_watermark_strip
Revises: 0007_scene_voice
Create Date: 2026-12-13

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008_watermark_strip"
down_revision: Union[str, None] = "0007_scene_voice"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "channels", sa.Column("strip_watermark_pct", sa.Float(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("channels", "strip_watermark_pct")
