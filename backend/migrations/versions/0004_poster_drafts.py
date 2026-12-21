"""poster_drafts

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-19 12:39:22.514733

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_unique_constraint(
        "uq_asset_business_id", "brand_assets", ["business_id", "id"]
    )
    op.create_unique_constraint(
        "uq_profile_owner_id", "business_profiles", ["user_id", "id"]
    )
    op.create_table(
        "poster_projects",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("business_id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=True),
        sa.Column("business_name", sa.String(), nullable=False),
        sa.Column("branch_name", sa.String(), nullable=True),
        sa.Column("title", sa.String(length=140), nullable=True),
        sa.Column("user_instructions", sa.String(), nullable=False),
        sa.Column("voice_transcription", sa.String(), nullable=False),
        sa.Column("poster_format", sa.String(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column(
            "selected_contacts", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("include_logo", sa.Boolean(), nullable=False),
        sa.Column("reference_asset_id", sa.Integer(), nullable=True),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status = 'draft'", name="poster_draft_only"),
        sa.CheckConstraint(
            "width BETWEEN 128 AND 6000 AND height BETWEEN 128 AND 6000 AND width * height <= 16000000",
            name="poster_safe_pixels",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "branch_id"],
            ["business_branches.business_id", "business_branches.id"],
            ondelete="SET NULL (branch_id)",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "reference_asset_id"],
            ["brand_assets.business_id", "brand_assets.id"],
            ondelete="SET NULL (reference_asset_id)",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "business_id"],
            ["business_profiles.user_id", "business_profiles.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "poster_business_branch",
        "poster_projects",
        ["business_id", "branch_id"],
        unique=False,
    )
    op.create_index(
        "poster_owner_recent",
        "poster_projects",
        ["user_id", "updated_at", "id"],
        unique=False,
    )
    op.create_index(
        "poster_reference", "poster_projects", ["reference_asset_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("poster_reference", table_name="poster_projects")
    op.drop_index("poster_owner_recent", table_name="poster_projects")
    op.drop_index("poster_business_branch", table_name="poster_projects")
    op.drop_table("poster_projects")
    op.drop_constraint("uq_profile_owner_id", "business_profiles", type_="unique")
    op.drop_constraint("uq_asset_business_id", "brand_assets", type_="unique")
