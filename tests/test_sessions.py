"""Anonymous table-session flow tests."""

from fastapi.testclient import TestClient

from app.main import app
from app.models import TableSession
from app.utils import utcnow


def scan(client, table):
    response = client.get(f"/t/{table.code}", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    return response


def place_order(client, item, quantity=1, **overrides):
    payload = {
        "items": [{"menu_item_id": item.id, "quantity": quantity}],
        **overrides,
    }
    return client.post("/api/orders", json=payload)


def test_scan_sets_cookie_and_activates_session(client, make_table):
    table = make_table(label="Table 4")
    scan(client, table)

    assert client.cookies.get("cafe_table")

    session = client.get("/api/session").json()
    assert session["active"] is True
    assert session["expired"] is False
    assert session["table"] == {"code": table.code, "label": "Table 4"}
    assert session["guest_name"] is None
    assert session["orders"] == []


def test_scan_reuses_the_same_open_session(client, make_table):
    table = make_table()
    scan(client, table)
    first_token = client.cookies.get("cafe_table")

    scan(client, table)
    assert client.cookies.get("cafe_table") == first_token


def test_scanning_another_table_starts_a_new_session(client, make_table):
    first = make_table(label="Table 1")
    second = make_table(label="Table 2")

    scan(client, first)
    first_token = client.cookies.get("cafe_table")
    scan(client, second)
    second_token = client.cookies.get("cafe_table")

    assert first_token != second_token
    assert client.get("/api/session").json()["table"]["label"] == "Table 2"


def test_order_inherits_table_and_guest_name(client, make_table, make_item):
    table = make_table(label="Table 4")
    item = make_item(price="180")
    scan(client, table)

    response = place_order(
        client,
        item,
        quantity=2,
        customer_name="Aarav",
        table_number="Fake 99",
    )
    assert response.status_code == 201
    order = response.json()

    assert order["table"] == {"code": table.code, "label": "Table 4"}
    assert order["table_number"] == "Table 4"
    assert order["customer_name"] == "Aarav"
    assert order["total_amount"] == 360

    session = client.get("/api/session").json()
    assert session["guest_name"] == "Aarav"
    assert [entry["order_number"] for entry in session["orders"]] == [
        order["order_number"]
    ]


def test_later_order_reuses_saved_guest_name(client, make_table, make_item):
    table = make_table()
    item = make_item()
    scan(client, table)

    saved = client.patch("/api/session", json={"guest_name": "Sita"})
    assert saved.status_code == 200
    assert saved.json()["guest_name"] == "Sita"

    order = place_order(client, item).json()
    assert order["customer_name"] == "Sita"


def test_two_phones_see_only_their_own_orders(client, make_table, make_item):
    item = make_item()
    table_one = make_table(label="Table 1")
    table_two = make_table(label="Table 2")

    scan(client, table_one)
    first_order = place_order(client, item).json()

    other_phone = TestClient(app)
    scan(other_phone, table_two)
    second_order = place_order(other_phone, item).json()

    first_session = client.get("/api/session").json()
    second_session = other_phone.get("/api/session").json()

    assert [entry["order_number"] for entry in first_session["orders"]] == [
        first_order["order_number"]
    ]
    assert [entry["order_number"] for entry in second_session["orders"]] == [
        second_order["order_number"]
    ]


def test_closed_session_is_reported_and_blocks_orders(
    client, make_table, make_item, db_session
):
    table = make_table()
    item = make_item()
    scan(client, table)

    token = client.cookies.get("cafe_table")
    session = db_session.query(TableSession).filter_by(token=token).one()
    session.closed_at = utcnow()
    db_session.commit()

    order = place_order(client, item)
    assert order.status_code == 401
    assert order.json()["error"]["code"] == "TABLE_SESSION_EXPIRED"

    state = client.get("/api/session").json()
    assert state["active"] is False
    assert state["expired"] is True

    # Once the stale cookie is cleared, ordering falls back to walk-in mode.
    assert place_order(client, item).status_code == 201


def test_customer_can_cancel_own_order_only(client, make_table, make_item):
    item = make_item()
    first_table = make_table(label="Table 1")
    second_table = make_table(label="Table 2")

    scan(client, first_table)
    order = place_order(client, item).json()

    response = client.post(f"/api/orders/{order['order_number']}/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"

    other_phone = TestClient(app)
    scan(other_phone, first_table)
    second_order = place_order(other_phone, item).json()

    forbidden = other_phone.post(f"/api/orders/{order['order_number']}/cancel")
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "ORDER_NOT_YOURS"

    allowed = other_phone.post(f"/api/orders/{second_order['order_number']}/cancel")
    assert allowed.status_code == 200
    assert allowed.json()["status"] == "CANCELLED"


def test_session_api_without_cookie(client):
    session = client.get("/api/session").json()
    assert session == {
        "active": False,
        "expired": False,
        "table": None,
        "guest_name": None,
        "orders": [],
    }
