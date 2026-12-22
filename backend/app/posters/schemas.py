from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

FORMATS = {
    "instagram_portrait": (1080, 1350),
    "instagram_square": (1080, 1080),
    "instagram_story": (1080, 1920),
    "whatsapp": (1080, 1080),
    "a4": (2480, 3508),
}
Id = Annotated[int, Field(gt=0, le=2147483647, strict=True)]
Pixels = Annotated[int, Field(ge=128, le=6000, strict=True)]
Short = Annotated[str, Field(max_length=140)]
Text = Annotated[str, Field(max_length=4000)]


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True
    )

    @field_validator("*", mode="before")
    @classmethod
    def clean(cls, value):
        if isinstance(value, str) and any(
            ord(c) < 32 and c not in "\n\r\t" for c in value
        ):
            raise ValueError("Unsupported control character")
        return value


class Content(Input):
    brand_name: Short = ""
    headline: Text = ""
    subheadline: Text = ""
    offer: Text = ""
    supporting_description: Text = ""
    call_to_action: Text = ""
    contact_details: Annotated[str, Field(max_length=32000)] = ""
    footer: Text = ""


class Create(Input):
    business_id: Id
    branch_id: Id | None = None
    title: Short | None = None
    user_instructions: Text = ""
    voice_transcription: Text = ""
    poster_format: Literal[
        "instagram_portrait",
        "instagram_square",
        "instagram_story",
        "whatsapp",
        "a4",
        "custom",
    ]
    width: Pixels
    height: Pixels
    selected_contact_ids: list[Id] = Field(default_factory=list, max_length=64)
    include_company_info: bool | None = None
    include_logo: bool = False
    include_business_name: bool = True
    include_description: bool = False
    include_address: bool = False
    include_branch_name: bool = True
    include_business_email: bool = False
    include_branch_email: bool = False
    include_website: bool = False
    reference_asset_id: Id | None = None

    @model_validator(mode="after")
    def validate_draft(self) -> Self:
        if not (self.user_instructions or self.voice_transcription):
            raise ValueError("Describe the poster")
        if self.width * self.height > 16_000_000 or (
            self.poster_format != "custom"
            and FORMATS[self.poster_format] != (self.width, self.height)
        ):
            raise ValueError("Invalid dimensions")
        if len(self.selected_contact_ids) != len(set(self.selected_contact_ids)):
            raise ValueError("Duplicate contact")
        return self


class Edit(Input):
    title: Short | None = None
    content: Content | None = None
    user_instructions: Text | None = None
    voice_transcription: Text | None = None


class Summary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    business_id: int
    business_name: str
    branch_id: int | None
    branch_name: str | None
    title: str | None
    poster_format: str
    width: int
    height: int
    status: Literal["draft"]
    created_at: datetime
    updated_at: datetime


class Snapshot(BaseModel):
    id: int | None
    label: str
    value: str


class Draft(Summary):
    user_instructions: str
    voice_transcription: str
    selected_contacts: list[Snapshot]
    include_logo: bool
    reference_asset_id: int | None
    content: Content

    @field_validator("content", mode="before")
    @classmethod
    def manual_fields(cls, value):
        if isinstance(value, dict):
            return {k: v for k, v in value.items() if k != "_generation"}
        return value
