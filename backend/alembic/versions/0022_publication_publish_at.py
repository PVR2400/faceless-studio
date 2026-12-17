"""add publications.publish_at (scheduled YouTube go-public time)

Revision ID: 0022_publication_publish_at
Revises: 0021_publication_job
Create Date: 2026-12-17

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0022_publication_publish_at"
down_revision: Union[str, None] = "0021_publication_job"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "publications",
        sa.Column("publish_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("publications", "publish_at")
