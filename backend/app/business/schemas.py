import re
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from app.core.errors import Problem

Name = Annotated[str, Field(min_length=1, max_length=140)]
Description = Annotated[str, Field(max_length=2000)]
Kind = Literal["logo", "secondary_logo", "reference"]
ContactType = Literal["phone", "email"]


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True
    )


class LocationPatch(Input):
    name: Name | None = None
    description: Description | None = None
    email: EmailStr | None = None
    address: Annotated[str, Field(max_length=500)] | None = None
    city: Name | None = None
    state: Name | None = None
    country: Name | None = None
    postal_code: Annotated[str, Field(max_length=32)] | None = None


class BusinessPatch(LocationPatch):
    category: Name | None = None
    website: HttpUrl | None = None


class BusinessIn(BusinessPatch):
    name: Name


class BranchPatch(LocationPatch):
    is_primary: bool = False


class BranchIn(BranchPatch):
    name: Name


class ContactPatch(Input):
    type: ContactType | None = None
    value: Annotated[str, Field(min_length=1, max_length=254)] | None = None
    label: Name | None = None
    description: Description | None = None
    branch_id: Annotated[int, Field(gt=0, le=2147483647)] | None = None
    is_primary: bool = False


class ContactIn(ContactPatch):
    type: ContactType
    value: str = Field(min_length=1, max_length=254)

    @model_validator(mode="after")
    def validate_value(self) -> Self:
        if self.type == "email":
            self.value = TypeAdapter(EmailStr).validate_python(self.value).lower()
        else:
            number = re.sub(r"[ ().-]", "", self.value)
            if not re.fullmatch(r"\+?[0-9]{7,15}", number):
                raise ValueError("Invalid phone")
            self.value = number
        return self


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="ignore")
    id: int
    created_at: datetime
    updated_at: datetime


class Profile(BusinessIn, Record):
    is_default: bool
    logo_id: int | None = None
    branch_count: int = 0


class BranchOut(BranchIn, Record):
    business_id: int


class ContactOut(ContactIn, Record):
    business_id: int


class AssetOut(Record):
    business_id: int
    kind: Kind
    size: int


def merged[T: Input](schema: type[T], record: object, patch: Input) -> T:
    fields = {key: getattr(record, key) for key in schema.model_fields}
    try:
        return schema.model_validate(fields | patch.model_dump(exclude_unset=True))
    except ValidationError:
        raise Problem(
            422, "invalid_input", "Check the required fields and contact details."
        ) from None
