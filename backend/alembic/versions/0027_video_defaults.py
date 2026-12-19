"""video defaults: channels.video_defaults (saved New Video settings)

Revision ID: 0027_video_defaults
Revises: 0026_host_faces
Create Date: 2026-12-19

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0027_video_defaults"
down_revision: Union[str, None] = "0026_host_faces"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("channels", sa.Column("video_defaults", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("channels", "video_defaults")
