from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.business.models import Record
from app.core.database import Base


class Poster(Record, Base):
    __tablename__ = "poster_projects"
    user_id: Mapped[int]
    business_id: Mapped[int]
    branch_id: Mapped[int | None]
    business_name: Mapped[str]
    branch_name: Mapped[str | None]
    title: Mapped[str | None] = mapped_column(String(140))
    user_instructions: Mapped[str]
    voice_transcription: Mapped[str]
    poster_format: Mapped[str]
    width: Mapped[int]
    height: Mapped[int]
    selected_contacts: Mapped[list[dict]] = mapped_column(JSONB)
    include_logo: Mapped[bool]
    reference_asset_id: Mapped[int | None]
    content: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(default="draft")
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "business_id"],
            ["business_profiles.user_id", "business_profiles.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["business_id", "branch_id"],
            ["business_branches.business_id", "business_branches.id"],
            ondelete="SET NULL (branch_id)",
        ),
        ForeignKeyConstraint(
            ["business_id", "reference_asset_id"],
            ["brand_assets.business_id", "brand_assets.id"],
            ondelete="SET NULL (reference_asset_id)",
        ),
        CheckConstraint("status = 'draft'", name="poster_draft_only"),
        CheckConstraint(
            "width BETWEEN 128 AND 6000 AND height BETWEEN 128 AND 6000 AND width * height <= 16000000",
            name="poster_safe_pixels",
        ),
        Index("poster_owner_recent", "user_id", "updated_at", "id"),
        Index("poster_business_branch", "business_id", "branch_id"),
        Index("poster_reference", "reference_asset_id"),
    )
