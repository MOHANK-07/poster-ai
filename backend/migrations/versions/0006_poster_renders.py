"""poster_renders

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-19 18:49:36.001688

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "poster_renders",
        sa.Column("poster_id", sa.Integer(), nullable=False),
        sa.Column("job", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("failure", sa.String(), nullable=True),
        sa.Column("storage_key", sa.String(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('generating','ready','failed') AND ((status='ready')=(storage_key IS NOT NULL)) AND ((status='failed')=(failure IS NOT NULL))",
            name="valid_render_state",
        ),
        sa.ForeignKeyConstraint(
            ["poster_id"], ["poster_workflows.poster_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("poster_id"),
        sa.UniqueConstraint("storage_key"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("poster_renders")
