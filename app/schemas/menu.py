"""Request and response models for the menu API."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Money


class CategoryCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"example": {"name": "Coffee", "sort_order": 1}},
    )

    name: str = Field(min_length=1, max_length=50)
    sort_order: int = Field(default=0, ge=0)


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    sort_order: int


class MenuItemCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={
            "example": {
                "name": "Cappuccino",
                "category_id": 1,
                "description": "Espresso with steamed milk",
                "price": 3.50,
                "is_available": True,
            }
        },
    )

    name: str = Field(min_length=1, max_length=100)
    category_id: int = Field(gt=0)
    description: str | None = Field(default=None, max_length=255)
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    is_available: bool = True


class MenuItemUpdate(BaseModel):
    """Partial update: only supplied fields are changed."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"example": {"price": 3.80, "is_available": False}},
    )

    name: str | None = Field(default=None, min_length=1, max_length=100)
    category_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=255)
    price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    is_available: bool | None = None


class MenuItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    price: Money
    is_available: bool
    category: CategoryRead
