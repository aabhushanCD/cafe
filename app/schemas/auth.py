"""Staff login schemas."""

from pydantic import BaseModel, ConfigDict, Field


class StaffLogin(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"example": {"pin": "123456"}},
    )

    pin: str = Field(min_length=4, max_length=12)
