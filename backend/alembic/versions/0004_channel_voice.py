"""add channels.tts_model + channels.tts_pace

Revision ID: 0004_channel_voice
Revises: 0003_visual_kind
Create Date: 2026-12-12

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_channel_voice"
down_revision: Union[str, None] = "0003_visual_kind"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "channels", sa.Column("tts_model", sa.String(length=30), nullable=True)
    )
    op.add_column(
        "channels", sa.Column("tts_pace", sa.Float(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("channels", "tts_pace")
    op.drop_column("channels", "tts_model")
