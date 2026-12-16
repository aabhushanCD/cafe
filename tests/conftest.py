"""Shared test fixtures: isolated in-memory database and HTTP client."""

from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models import Category, MenuItem, Table
from app.utils import to_money


@pytest.fixture(autouse=True)
def disable_staff_auth():
    """Keep staff endpoints open in tests unless a test enables the PIN."""
    original = settings.staff_pin
    settings.staff_pin = ""
    yield
    settings.staff_pin = original


@pytest.fixture()
def engine():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(test_engine)
    yield test_engine
    Base.metadata.drop_all(test_engine)
    test_engine.dispose()


@pytest.fixture()
def db_session(engine) -> Iterator[Session]:
    testing_session = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = testing_session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session) -> Iterator[TestClient]:
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def make_category(db_session):
    def _make(name: str | None = None, sort_order: int = 1) -> Category:
        category = Category(
            name=name or f"Category {uuid4().hex[:6]}",
            sort_order=sort_order,
        )
        db_session.add(category)
        db_session.commit()
        db_session.refresh(category)
        return category

    return _make


@pytest.fixture()
def make_item(db_session, make_category):
    def _make(
        *,
        category: Category | None = None,
        name: str = "Cappuccino",
        price: str = "180",
        is_available: bool = True,
        description: str = "Espresso with steamed milk",
    ) -> MenuItem:
        item = MenuItem(
            category_id=(category or make_category()).id,
            name=name,
            description=description,
            price=to_money(price),
            is_available=is_available,
        )
        db_session.add(item)
        db_session.commit()
        db_session.refresh(item)
        return item

    return _make


@pytest.fixture()
def make_table(db_session):
    def _make(
        *,
        label: str = "Table 1",
        code: str | None = None,
        is_active: bool = True,
    ) -> Table:
        table = Table(
            code=code or uuid4().hex[:6],
            label=label,
            is_active=is_active,
        )
        db_session.add(table)
        db_session.commit()
        db_session.refresh(table)
        return table

    return _make
