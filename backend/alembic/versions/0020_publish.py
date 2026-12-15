"""add platform_connections + publications (YouTube/FB/IG publishing)

Revision ID: 0020_publish
Revises: 0019_social_shots
Create Date: 2026-12-15

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0020_publish"
down_revision: Union[str, None] = "0019_social_shots"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "platform_connections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("channel_id", sa.Integer(), sa.ForeignKey("channels.id"), nullable=False),
        sa.Column("platform", sa.String(20), nullable=False),
        sa.Column("external_id", sa.String(255), nullable=True),
        sa.Column("display_name", sa.String(255), nullable=True),
        sa.Column("access_token_enc", sa.Text(), nullable=True),
        sa.Column("refresh_token_enc", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scopes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default="now()"),
        sa.UniqueConstraint("channel_id", "platform", name="uq_conn_channel_platform"),
    )
    op.create_index("ix_platform_connections_channel_id", "platform_connections", ["channel_id"])
    op.create_table(
        "publications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("video_id", sa.Integer(), sa.ForeignKey("videos.id"), nullable=False),
        sa.Column("connection_id", sa.Integer(), sa.ForeignKey("platform_connections.id"), nullable=False),
        sa.Column("platform", sa.String(20), nullable=False),
        sa.Column("asset_kind", sa.String(20), nullable=False, server_default="video"),
        sa.Column("external_id", sa.String(255), nullable=True),
        sa.Column("url", sa.String(1024), nullable=True),
        sa.Column("privacy", sa.String(20), nullable=True),
        sa.Column("status", sa.String(20), nullable=True, server_default="queued"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default="now()"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default="now()"),
    )
    op.create_index("ix_publications_video_id", "publications", ["video_id"])


def downgrade() -> None:
    op.drop_index("ix_publications_video_id", table_name="publications")
    op.drop_table("publications")
    op.drop_index("ix_platform_connections_channel_id", table_name="platform_connections")
    op.drop_table("platform_connections")
