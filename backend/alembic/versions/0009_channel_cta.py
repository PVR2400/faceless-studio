"""add channels.intro_text / subscribe_mid_text / subscribe_end_text

Revision ID: 0009_channel_cta
Revises: 0008_watermark_strip
Create Date: 2026-12-13

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009_channel_cta"
down_revision: Union[str, None] = "0008_watermark_strip"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("channels", sa.Column("intro_text", sa.Text(), nullable=True))
    op.add_column(
        "channels", sa.Column("subscribe_mid_text", sa.Text(), nullable=True)
    )
    op.add_column(
        "channels", sa.Column("subscribe_end_text", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("channels", "subscribe_end_text")
    op.drop_column("channels", "subscribe_mid_text")
    op.drop_column("channels", "intro_text")
