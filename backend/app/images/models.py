from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.database import Base
from app.posters.models import Poster


class Render(Base):
    __tablename__ = "poster_renders"
    poster_id: Mapped[int] = mapped_column(
        ForeignKey("poster_workflows.poster_id", ondelete="CASCADE"), primary_key=True
    )
    job: Mapped[str]
    status: Mapped[str]
    failure: Mapped[str | None]
    storage_key: Mapped[str | None] = mapped_column(unique=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    __table_args__ = (
        CheckConstraint(
            "status IN ('generating','ready','failed') AND ((status='ready')=(storage_key IS NOT NULL)) AND ((status='failed')=(failure IS NOT NULL))",
            name="valid_render_state",
        ),
    )


def render_keys(db: Session, **project: int) -> list[str]:
    # Lock pending jobs too, so a late worker can't publish during deletion.
    ids = select(Poster.id).filter_by(**project)
    return [
        key
        for key in db.scalars(
            select(Render.storage_key)
            .where(Render.poster_id.in_(ids))
            .with_for_update()
        )
        if key
    ]
