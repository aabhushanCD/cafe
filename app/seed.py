"""Create tables and load a small demo menu for a fresh database.

Prices are in Nepali rupees (NPR).
"""

import secrets

from sqlalchemy import func, select

from app import models  # noqa: F401  (registers models on Base.metadata)
from app.database import Base, SessionLocal, engine
from app.models import Category, MenuItem, Table
from app.utils import to_money

DEMO_MENU: list[tuple[str, int, list[tuple[str, float, str]]]] = [
    (
        "Coffee",
        1,
        [
            ("Espresso", 120, "Double shot, intense and smooth"),
            ("Americano", 150, "Espresso topped with hot water"),
            ("Cappuccino", 180, "Espresso with steamed milk foam"),
            ("Flat White", 200, "Velvety microfoam and double espresso"),
            ("Mocha", 220, "Espresso, chocolate and steamed milk"),
        ],
    ),
    (
        "Tea",
        2,
        [
            ("Green Tea", 90, "Loose-leaf sencha"),
            ("Masala Chai", 100, "Black tea with milk and spices"),
            ("Earl Grey", 100, "Bergamot black tea"),
        ],
    ),
    (
        "Cold Drinks",
        3,
        [
            ("Iced Latte", 230, "Double espresso over milk and ice"),
            ("Cold Brew", 240, "Steeped for 18 hours, served over ice"),
            ("Lemonade", 150, "Fresh lemon, mint and soda"),
            ("Mango Smoothie", 260, "Mango, yoghurt and honey"),
        ],
    ),
    (
        "Bakery",
        4,
        [
            ("Butter Croissant", 160, "Baked fresh every morning"),
            ("Blueberry Muffin", 180, "With a crumble top"),
            ("Cinnamon Roll", 190, "Soft, glazed and warm"),
            ("Chocolate Brownie", 170, "Fudgy, with walnut pieces"),
        ],
    ),
    (
        "Snacks",
        5,
        [
            ("Grilled Cheese", 280, "Sourdough and three cheeses"),
            ("Chicken Panini", 350, "Grilled chicken, pesto and mozzarella"),
            ("Veg Wrap", 260, "Hummus, roasted vegetables and greens"),
        ],
    ),
]

DEMO_TABLES = [f"Table {number}" for number in range(1, 9)]

CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def create_tables() -> None:
    Base.metadata.create_all(bind=engine)


def _new_code(existing: set[str]) -> str:
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        if code not in existing:
            existing.add(code)
            return code


def seed_demo_data() -> bool:
    """Insert demo menu items and tables when they do not exist yet.

    Returns ``True`` when rows were inserted (so startup stays idempotent).
    """
    inserted = False

    with SessionLocal() as db:
        categories = db.scalar(select(func.count()).select_from(Category)) or 0
        if categories == 0:
            for category_name, sort_order, items in DEMO_MENU:
                category = Category(name=category_name, sort_order=sort_order)
                db.add(category)
                db.flush()
                for item_name, price, description in items:
                    db.add(
                        MenuItem(
                            category_id=category.id,
                            name=item_name,
                            description=description,
                            price=to_money(price),
                            is_available=True,
                        )
                    )
            inserted = True

        tables = db.scalar(select(func.count()).select_from(Table)) or 0
        if tables == 0:
            codes: set[str] = set()
            for label in DEMO_TABLES:
                db.add(Table(code=_new_code(codes), label=label, is_active=True))
            inserted = True

        db.commit()
        return inserted
