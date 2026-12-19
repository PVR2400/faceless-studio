"""host faces: channels.host_faces (JSON list of the creator's thumbnail photos)

Revision ID: 0026_host_faces
Revises: 0025_host_clips
Create Date: 2026-12-19

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0026_host_faces"
down_revision: Union[str, None] = "0025_host_clips"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("channels", sa.Column("host_faces", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("channels", "host_faces")
