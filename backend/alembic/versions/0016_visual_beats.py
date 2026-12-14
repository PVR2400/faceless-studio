"""add scenes.visual_beats (user-edited per-beat prompts for sub-visual generation)

Revision ID: 0016_visual_beats
Revises: 0015_sub_visuals
Create Date: 2026-12-14

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0016_visual_beats"
down_revision: Union[str, None] = "0015_sub_visuals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("scenes", sa.Column("visual_beats", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("scenes", "visual_beats")
