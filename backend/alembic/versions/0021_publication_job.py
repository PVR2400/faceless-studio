"""add publications.job_id (link publication -> its publish job for reconciliation)

Revision ID: 0021_publication_job
Revises: 0020_publish
Create Date: 2026-12-15

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0021_publication_job"
down_revision: Union[str, None] = "0020_publish"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("publications", sa.Column("job_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("publications", "job_id")
