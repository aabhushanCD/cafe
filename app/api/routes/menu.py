"""Menu endpoints: public browsing plus staff management."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Pagination, pagination, require_staff
from app.database import get_db
from app.schemas.common import ErrorResponse, Page
from app.schemas.menu import (
    CategoryCreate,
    CategoryRead,
    MenuItemCreate,
    MenuItemRead,
    MenuItemUpdate,
)
from app.services import menu_service

router = APIRouter(prefix="/menu", tags=["Menu"])

NOT_FOUND = {404: {"model": ErrorResponse}}
CONFLICT = {409: {"model": ErrorResponse}}


@router.get(
    "/categories",
    response_model=list[CategoryRead],
    summary="List menu categories",
)
def list_categories(db: Session = Depends(get_db)):
    return menu_service.list_categories(db)


@router.post(
    "/categories",
    response_model=CategoryRead,
    status_code=201,
    summary="Create a menu category (staff)",
    responses=CONFLICT,
    dependencies=[Depends(require_staff)],
)
def create_category(payload: CategoryCreate, db: Session = Depends(get_db)):
    return menu_service.create_category(db, payload)


@router.get(
    "/items",
    response_model=Page[MenuItemRead],
    summary="List menu items",
)
def list_items(
    category_id: int | None = Query(default=None, gt=0, description="Filter by category"),
    available_only: bool = Query(default=False, description="Hide unavailable items"),
    search: str | None = Query(default=None, max_length=100, description="Name search"),
    page: Pagination = Depends(pagination),
    db: Session = Depends(get_db),
):
    items, total = menu_service.list_items(
        db,
        category_id=category_id,
        available_only=available_only,
        search=search,
        limit=page.limit,
        offset=page.offset,
    )
    return Page[MenuItemRead](
        items=[MenuItemRead.model_validate(item) for item in items],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get(
    "/items/{item_id}",
    response_model=MenuItemRead,
    summary="Get a menu item",
    responses=NOT_FOUND,
)
def get_item(item_id: int, db: Session = Depends(get_db)):
    return menu_service.get_item(db, item_id)


@router.post(
    "/items",
    response_model=MenuItemRead,
    status_code=201,
    summary="Create a menu item (staff)",
    responses={**NOT_FOUND, **CONFLICT},
    dependencies=[Depends(require_staff)],
)
def create_item(payload: MenuItemCreate, db: Session = Depends(get_db)):
    return menu_service.create_item(db, payload)


@router.patch(
    "/items/{item_id}",
    response_model=MenuItemRead,
    summary="Update price, availability or details (staff)",
    responses=NOT_FOUND,
    dependencies=[Depends(require_staff)],
)
def update_item(
    item_id: int,
    payload: MenuItemUpdate,
    db: Session = Depends(get_db),
):
    return menu_service.update_item(db, item_id, payload)
