"""add channels.visual_style_prompt (per-channel visual consistency lock)

Revision ID: 0014_visual_style
Revises: 0013_clean_master
Create Date: 2026-12-14

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014_visual_style"
down_revision: Union[str, None] = "0013_clean_master"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("channels", sa.Column("visual_style_prompt", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("channels", "visual_style_prompt")
