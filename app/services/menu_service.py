"""Menu browsing and staff menu management."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.exceptions import ConflictError, NotFoundError
from app.models import Category, MenuItem
from app.schemas.menu import CategoryCreate, MenuItemCreate, MenuItemUpdate
from app.utils import to_money


def list_categories(db: Session) -> list[Category]:
    statement = select(Category).order_by(Category.sort_order, Category.name)
    return list(db.scalars(statement))


def create_category(db: Session, payload: CategoryCreate) -> Category:
    existing = db.scalar(select(Category.id).where(Category.name == payload.name))
    if existing is not None:
        raise ConflictError(
            f"Category '{payload.name}' already exists.",
            code="CATEGORY_EXISTS",
        )

    category = Category(name=payload.name, sort_order=payload.sort_order)
    db.add(category)
    try:
        db.commit()
    except IntegrityError as exc:  # defensive: unique constraint backstop
        db.rollback()
        raise ConflictError(
            f"Category '{payload.name}' already exists.",
            code="CATEGORY_EXISTS",
        ) from exc
    db.refresh(category)
    return category


def list_items(
    db: Session,
    *,
    category_id: int | None = None,
    available_only: bool = False,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[MenuItem], int]:
    conditions = []
    if category_id is not None:
        conditions.append(MenuItem.category_id == category_id)
    if available_only:
        conditions.append(MenuItem.is_available.is_(True))
    if search and search.strip():
        conditions.append(MenuItem.name.ilike(f"%{search.strip()}%"))

    total = (
        db.scalar(select(func.count()).select_from(MenuItem).where(*conditions)) or 0
    )

    statement = (
        select(MenuItem)
        .options(joinedload(MenuItem.category))
        .where(*conditions)
        .order_by(MenuItem.category_id, MenuItem.name)
        .limit(limit)
        .offset(offset)
    )
    items = list(db.scalars(statement).unique())
    return items, total


def get_item(db: Session, item_id: int) -> MenuItem:
    statement = (
        select(MenuItem)
        .options(joinedload(MenuItem.category))
        .where(MenuItem.id == item_id)
    )
    item = db.scalar(statement)
    if item is None:
        raise NotFoundError(
            f"Menu item {item_id} does not exist.",
            code="MENU_ITEM_NOT_FOUND",
        )
    return item


def get_category(db: Session, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise NotFoundError(
            f"Category {category_id} does not exist.",
            code="CATEGORY_NOT_FOUND",
        )
    return category


def create_item(db: Session, payload: MenuItemCreate) -> MenuItem:
    get_category(db, payload.category_id)

    item = MenuItem(
        category_id=payload.category_id,
        name=payload.name,
        description=payload.description,
        price=to_money(payload.price),
        is_available=payload.is_available,
    )
    db.add(item)
    db.commit()
    return get_item(db, item.id)


def update_item(db: Session, item_id: int, payload: MenuItemUpdate) -> MenuItem:
    item = get_item(db, item_id)
    changes = payload.model_dump(exclude_unset=True)

    # ``null`` for these fields would violate NOT NULL; treat it as "unchanged".
    # ``description`` may legitimately be cleared with ``null``.
    for field in ("name", "category_id", "price", "is_available"):
        if field in changes and changes[field] is None:
            changes.pop(field)

    if "category_id" in changes:
        get_category(db, changes["category_id"])
    if "price" in changes:
        changes["price"] = to_money(changes["price"])

    for field, value in changes.items():
        setattr(item, field, value)

    db.commit()
    return get_item(db, item_id)
