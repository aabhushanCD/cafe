"""Health and menu API tests."""

from app.models import MenuItem


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_list_categories(client, make_category):
    make_category(name="Coffee", sort_order=2)
    make_category(name="Bakery", sort_order=1)

    response = client.get("/api/menu/categories")
    assert response.status_code == 200
    names = [category["name"] for category in response.json()]
    assert names == ["Bakery", "Coffee"]


def test_create_category_and_item(client):
    category = client.post("/api/menu/categories", json={"name": "Coffee", "sort_order": 1})
    assert category.status_code == 201
    category_id = category.json()["id"]

    created = client.post(
        "/api/menu/items",
        json={
            "name": "Cappuccino",
            "category_id": category_id,
            "description": "Espresso with steamed milk",
            "price": "3.50",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Cappuccino"
    assert body["price"] == 3.5
    assert body["is_available"] is True
    assert body["category"]["name"] == "Coffee"


def test_duplicate_category_is_rejected(client, make_category):
    make_category(name="Coffee")
    response = client.post("/api/menu/categories", json={"name": "Coffee"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CATEGORY_EXISTS"


def test_create_item_with_unknown_category(client):
    response = client.post(
        "/api/menu/items",
        json={"name": "Latte", "category_id": 999, "price": "3.00"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CATEGORY_NOT_FOUND"


def test_invalid_price_is_validation_error(client, make_category):
    category = make_category()
    response = client.post(
        "/api/menu/items",
        json={"name": "Latte", "category_id": category.id, "price": "0"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_filter_search_and_availability(client, make_item):
    coffee = make_item(name="Flat White", price="3.80")
    make_item(name="Butter Croissant", price="3.00", category=None)
    make_item(name="Sold Out Mocha", price="4.20", is_available=False)

    all_items = client.get("/api/menu/items").json()
    assert all_items["total"] == 3

    available = client.get("/api/menu/items?available_only=true").json()
    assert available["total"] == 2

    by_category = client.get(f"/api/menu/items?category_id={coffee.category_id}").json()
    assert {item["name"] for item in by_category["items"]} == {"Flat White"}

    searched = client.get("/api/menu/items?search=crois").json()
    assert searched["total"] == 1
    assert searched["items"][0]["name"] == "Butter Croissant"


def test_pagination(client, make_item):
    for index in range(3):
        make_item(name=f"Item {index}")

    first = client.get("/api/menu/items?limit=2&offset=0").json()
    second = client.get("/api/menu/items?limit=2&offset=2").json()

    assert first["total"] == 3
    assert len(first["items"]) == 2
    assert len(second["items"]) == 1
    assert first["limit"] == 2


def test_pagination_bounds(client):
    assert client.get("/api/menu/items?limit=0").status_code == 422
    assert client.get("/api/menu/items?limit=101").status_code == 422


def test_get_item_and_404(client, make_item):
    item = make_item(name="Espresso")
    found = client.get(f"/api/menu/items/{item.id}")
    assert found.status_code == 200
    assert found.json()["name"] == "Espresso"

    missing = client.get("/api/menu/items/9999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "MENU_ITEM_NOT_FOUND"


def test_patch_item_availability_and_price(client, make_item):
    item = make_item(price="3.50")

    response = client.patch(
        f"/api/menu/items/{item.id}",
        json={"price": "3.80", "is_available": False},
    )
    assert response.status_code == 200
    assert response.json()["price"] == 3.8
    assert response.json()["is_available"] is False

    unavailable = client.post(
        "/api/orders",
        json={"items": [{"menu_item_id": item.id, "quantity": 1}]},
    )
    assert unavailable.status_code == 409
    assert unavailable.json()["error"]["code"] == "MENU_ITEM_UNAVAILABLE"


def test_patch_rejects_unknown_category(client, make_item, db_session):
    item = make_item()
    response = client.patch(f"/api/menu/items/{item.id}", json={"category_id": 999})
    assert response.status_code == 404
    assert db_session.get(MenuItem, item.id).name == item.name


def test_patch_forbids_unknown_fields(client, make_item):
    item = make_item()
    response = client.patch(f"/api/menu/items/{item.id}", json={"secret": True})
    assert response.status_code == 422


def test_patch_null_name_is_ignored_but_description_can_clear(client, make_item):
    item = make_item(name="Latte", description="With milk")
    response = client.patch(
        f"/api/menu/items/{item.id}",
        json={"name": None, "description": None},
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Latte"
    assert response.json()["description"] is None
