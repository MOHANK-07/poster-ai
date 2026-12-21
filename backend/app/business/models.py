from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Record:
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.clock_timestamp(),
    )


class Location:
    name: Mapped[str] = mapped_column(String(140))
    description: Mapped[str | None]
    email: Mapped[str | None] = mapped_column(String(254))
    address: Mapped[str | None]
    city: Mapped[str | None]
    state: Mapped[str | None]
    postal_code: Mapped[str | None]
    country: Mapped[str | None]


class Business(Record, Location, Base):
    __tablename__ = "business_profiles"
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[str | None]
    website: Mapped[str | None]
    is_default: Mapped[bool]
    __table_args__ = (
        Index(
            "one_default_business",
            "user_id",
            unique=True,
            postgresql_where=text("is_default"),
        ),
        CheckConstraint("length(trim(name)) > 0", name="business_name_required"),
        UniqueConstraint("user_id", "id", name="uq_profile_owner_id"),
    )


class Owned:
    business_id: Mapped[int] = mapped_column(
        ForeignKey("business_profiles.id", ondelete="CASCADE"), index=True
    )


class Branch(Record, Location, Owned, Base):
    __tablename__ = "business_branches"
    is_primary: Mapped[bool]
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        Index(
            "one_primary_branch",
            "business_id",
            unique=True,
            postgresql_where=text("is_primary"),
        ),
        CheckConstraint("length(trim(name)) > 0", name="branch_name_required"),
    )


class Contact(Record, Owned, Base):
    __tablename__ = "business_contacts"
    branch_id: Mapped[int | None]
    type: Mapped[str]
    value: Mapped[str]
    label: Mapped[str | None]
    description: Mapped[str | None]
    is_primary: Mapped[bool]
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "branch_id"],
            ["business_branches.business_id", "business_branches.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "type IN ('phone','email') AND length(trim(value)) > 0",
            name="valid_contact",
        ),
        Index(
            "unique_contact",
            "business_id",
            "branch_id",
            "type",
            "value",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
        Index(
            "one_primary_contact",
            "business_id",
            "branch_id",
            "type",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text("is_primary"),
        ),
    )


class Asset(Record, Owned, Base):
    __tablename__ = "brand_assets"
    kind: Mapped[str]
    storage_key: Mapped[str] = mapped_column(unique=True)
    size: Mapped[int]
    __table_args__ = (
        UniqueConstraint("business_id", "id", name="uq_asset_business_id"),
        CheckConstraint(
            "kind IN ('logo','secondary_logo','reference') AND size > 0",
            name="valid_asset",
        ),
        Index(
            "one_logo_per_kind",
            "business_id",
            "kind",
            unique=True,
            postgresql_where=text("kind <> 'reference'"),
        ),
    )
