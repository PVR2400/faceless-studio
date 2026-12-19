"""host clips: channels.host_clips (JSON list of the creator's recorded clips)

Revision ID: 0025_host_clips
Revises: 0024_lesson_mode
Create Date: 2026-12-19

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0025_host_clips"
down_revision: Union[str, None] = "0024_lesson_mode"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("channels", sa.Column("host_clips", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("channels", "host_clips")
