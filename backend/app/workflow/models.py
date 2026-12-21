from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Workflow(Base):
    __tablename__ = "poster_workflows"
    poster_id: Mapped[int] = mapped_column(
        ForeignKey("poster_projects.id", ondelete="CASCADE"), primary_key=True
    )
    thread_id: Mapped[str] = mapped_column(unique=True)
    status: Mapped[str]
    revision: Mapped[int]
    content: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    failure: Mapped[str | None]
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        onupdate=func.clock_timestamp(),
    )
    __table_args__ = (
        CheckConstraint(
            "status IN ('generating','review','approved','failed','ready') AND revision > 0 AND ((status='approved')=(approved_at IS NOT NULL))",
            name="valid_workflow_state",
        ),
    )
