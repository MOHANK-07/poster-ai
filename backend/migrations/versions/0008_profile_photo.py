"""Private profile photo reference for existing and new users."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    op.add_column("users", sa.Column("photo_key", sa.String(), nullable=True))


def downgrade():
    if op.get_bind().scalar(
        sa.text("SELECT count(*) FROM users WHERE photo_key IS NOT NULL")
    ):
        raise RuntimeError("Refusing to discard private photo references.")
    op.drop_column("users", "photo_key")
