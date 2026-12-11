"""add scenes.visual_kind

Revision ID: 0003_visual_kind
Revises: 0002_scene_keywords
Create Date: 2026-12-11

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_visual_kind"
down_revision: Union[str, None] = "0002_scene_keywords"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "scenes", sa.Column("visual_kind", sa.String(length=20), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("scenes", "visual_kind")
