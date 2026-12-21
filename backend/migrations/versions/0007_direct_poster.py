"""Allow finished posters without creating approval records."""

from alembic import op

revision = "0007"
down_revision = "0006"


def constraint(states: str) -> None:
    op.drop_constraint("valid_workflow_state", "poster_workflows", type_="check")
    op.create_check_constraint(
        "valid_workflow_state",
        "poster_workflows",
        f"status IN ({states}) AND revision > 0 AND ((status='approved')=(approved_at IS NOT NULL))",
    )


def upgrade() -> None:
    constraint("'generating','review','approved','failed','ready'")


def downgrade() -> None:
    # An older application cannot represent direct results. Keep their render
    # records and files available without inventing an approval timestamp.
    op.execute("UPDATE poster_workflows SET status='review' WHERE status='ready'")
    constraint("'generating','review','approved','failed'")
