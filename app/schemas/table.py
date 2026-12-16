"""Schemas for dining tables and QR codes."""

from pydantic import BaseModel, ConfigDict, Field


class TableRef(BaseModel):
    """Small table reference embedded in orders and sessions."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    label: str


class TableCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"example": {"label": "Table 9"}},
    )

    label: str = Field(min_length=1, max_length=30)


class TableUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"example": {"label": "Window Table", "is_active": True}},
    )

    label: str | None = Field(default=None, min_length=1, max_length=30)
    is_active: bool | None = None


class TableRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    label: str
    is_active: bool
    # Filled in by the API so staff can verify what a printed QR contains.
    scan_url: str | None = None
