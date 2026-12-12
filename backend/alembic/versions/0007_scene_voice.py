"""add scenes.voice_id / tts_model / tts_pace (per-scene voice overrides)

Revision ID: 0007_scene_voice
Revises: 0006_watermark_style
Create Date: 2026-12-12

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007_scene_voice"
down_revision: Union[str, None] = "0006_watermark_style"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "scenes", sa.Column("voice_id", sa.String(length=255), nullable=True)
    )
    op.add_column(
        "scenes", sa.Column("tts_model", sa.String(length=30), nullable=True)
    )
    op.add_column("scenes", sa.Column("tts_pace", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("scenes", "tts_pace")
    op.drop_column("scenes", "tts_model")
    op.drop_column("scenes", "voice_id")
