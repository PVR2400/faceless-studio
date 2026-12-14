"""add scenes.sub_visuals + channels.visual_segment_seconds (visual every ~5s)

Revision ID: 0015_sub_visuals
Revises: 0014_visual_style
Create Date: 2026-12-14

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0015_sub_visuals"
down_revision: Union[str, None] = "0014_visual_style"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("scenes", sa.Column("sub_visuals", sa.Text(), nullable=True))
    op.add_column("channels", sa.Column("visual_segment_seconds", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("channels", "visual_segment_seconds")
    op.drop_column("scenes", "sub_visuals")
