"""Order creation, pricing snapshots, listing and validation tests."""

import pytest


def place_order(client, item, quantity=1, **extra):
    payload = {"items": [{"menu_item_id": item.id, "quantity": quantity}], **extra}
    return client.post("/api/orders", json=payload)


def test_create_order_prices_and_details(client, make_item):
    coffee = make_item(name="Cappuccino", price="3.50")
    bakery = make_item(name="Croissant", price="4.25")

    response = client.post(
        "/api/orders",
        json={
            "customer_name": "Aarav",
            "table_number": "T-04",
            "notes": "No sugar",
            "items": [
                {"menu_item_id": coffee.id, "quantity": 2},
                {"menu_item_id": bakery.id, "quantity": 1},
            ],
        },
    )
    assert response.status_code == 201
    order = response.json()

    assert order["order_number"].startswith("ORD-")
    assert order["order_number"][4:].isdigit()
    assert order["status"] == "PENDING"
    assert order["customer_name"] == "Aarav"
    assert order["table_number"] == "T-04"
    assert order["total_amount"] == 11.25
    assert [line["quantity"] for line in order["items"]] == [2, 1]
    assert [line["name"] for line in order["items"]] == ["Cappuccino", "Croissant"]
    assert order["items"][0]["line_total"] == 7.0
    assert len(order["status_history"]) == 1
    assert order["status_history"][0]["from_status"] is None
    assert order["status_history"][0]["to_status"] == "PENDING"


def test_duplicate_menu_items_are_merged(client, make_item):
    item = make_item(price="2.50")
    response = client.post(
        "/api/orders",
        json={
            "items": [
                {"menu_item_id": item.id, "quantity": 1},
                {"menu_item_id": item.id, "quantity": 2},
            ]
        },
    )
    assert response.status_code == 201
    order = response.json()
    assert len(order["items"]) == 1
    assert order["items"][0]["quantity"] == 3
    assert order["total_amount"] == 7.5


def test_price_snapshot_survives_menu_change(client, make_item):
    item = make_item(name="Mocha", price="4.00")
    order = place_order(client, item, quantity=2).json()
    assert order["total_amount"] == 8.0

    client.patch(f"/api/menu/items/{item.id}", json={"price": "9.99"})
    detail = client.get(f"/api/orders/{order['order_number']}").json()
    assert detail["items"][0]["unit_price"] == 4.0
    assert detail["total_amount"] == 8.0


def test_unavailable_item_rejected(client, make_item):
    item = make_item(name="Muffin", is_available=False)
    response = place_order(client, item)
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "MENU_ITEM_UNAVAILABLE"
    assert error["details"][0]["name"] == "Muffin"


def test_unknown_item_rejected(client, make_item):
    item = make_item()
    response = client.post(
        "/api/orders",
        json={"items": [{"menu_item_id": item.id + 1000, "quantity": 1}]},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "MENU_ITEM_NOT_FOUND"


def test_merged_quantity_over_limit_rejected(client, make_item):
    item = make_item()
    response = client.post(
        "/api/orders",
        json={
            "items": [
                {"menu_item_id": item.id, "quantity": 30},
                {"menu_item_id": item.id, "quantity": 30},
            ]
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "QUANTITY_LIMIT_EXCEEDED"


@pytest.mark.parametrize(
    "payload",
    [
        {"items": []},
        {"items": [{"menu_item_id": 1, "quantity": 0}]},
        {"items": [{"menu_item_id": 1, "quantity": 51}]},
        {"items": [{"menu_item_id": 1, "quantity": 1}], "unexpected": "field"},
    ],
)
def test_invalid_order_payloads(client, make_item, payload):
    make_item()
    response = client.post("/api/orders", json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_order_number_is_sequential_and_unique(client, make_item):
    item = make_item()
    first = place_order(client, item).json()["order_number"]
    second = place_order(client, item).json()["order_number"]
    assert first != second
    assert int(second.split("-")[1]) == int(first.split("-")[1]) + 1


def test_get_missing_order(client):
    response = client.get("/api/orders/ORD-99999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ORDER_NOT_FOUND"


def test_get_order_is_case_insensitive(client, make_item):
    order = place_order(client, make_item()).json()
    response = client.get(f"/api/orders/{order['order_number'].lower()}")
    assert response.status_code == 200
    assert response.json()["order_number"] == order["order_number"]


def test_list_orders_filters(client, make_item):
    item = make_item()
    first = place_order(client, item, customer_name="A").json()
    second = place_order(client, item, customer_name="B").json()
    client.patch(f"/api/orders/{first['order_number']}/status", json={"status": "PREPARING"})

    everything = client.get("/api/orders").json()
    assert everything["total"] == 2
    assert everything["items"][0]["order_number"] == second["order_number"]  # newest first

    preparing = client.get("/api/orders?status=PREPARING").json()
    assert preparing["total"] == 1
    assert preparing["items"][0]["customer_name"] == "A"

    day = first["created_at"][:10]
    same_day = client.get(f"/api/orders?date={day}").json()
    assert same_day["total"] == 2

    other_day = client.get("/api/orders?date=1999-01-01").json()
    assert other_day["total"] == 0


def test_list_orders_summary_contains_lines(client, make_item):
    item = make_item(name="Iced Latte")
    place_order(client, item, quantity=2)
    row = client.get("/api/orders").json()["items"][0]
    assert row["item_count"] == 2
    assert row["items"][0]["name"] == "Iced Latte"

    assert client.get("/api/orders?limit=0").status_code == 422


def test_list_orders_rejects_bad_status(client):
    response = client.get("/api/orders?status=NOT_A_STATUS")
    assert response.status_code == 422
