"""add scenes.image_keywords

Revision ID: 0002_scene_keywords
Revises: 0001_initial
Create Date: 2026-12-11

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_scene_keywords"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "scenes", sa.Column("image_keywords", sa.String(length=255), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("scenes", "image_keywords")
