"""Shared-PIN staff authentication tests."""

import pytest
from starlette.websockets import WebSocketDisconnect

from app.api.routes import auth as auth_routes
from app.config import settings


def enable_pin(pin: str = "246810") -> None:
    settings.staff_pin = pin
    auth_routes._failures.clear()


def login(client, pin: str = "246810"):
    return client.post("/api/staff/login", json={"pin": pin})


def test_staff_endpoints_require_login(client):
    enable_pin()

    blocked = client.get("/api/orders")
    assert blocked.status_code == 401
    assert blocked.json()["error"]["code"] == "STAFF_AUTH_REQUIRED"

    page = client.get("/staff", follow_redirects=False)
    assert page.status_code == 303
    assert page.headers["location"] == "/staff/login"

    assert client.get("/api/tables").status_code == 401

    wrong = login(client, "000000")
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "INVALID_PIN"

    good = login(client)
    assert good.status_code == 200
    assert good.json() == {"ok": True}

    assert client.get("/api/orders").status_code == 200
    assert client.get("/staff").status_code == 200
    assert client.get("/api/tables").status_code == 200

    logout = client.post("/api/staff/logout")
    assert logout.status_code == 200
    assert client.get("/api/orders").status_code == 401


def test_login_is_unavailable_without_configured_pin(client):
    # The autouse test fixture leaves settings.staff_pin empty.
    response = login(client, "123456")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "STAFF_PIN_NOT_CONFIGURED"

    # Without a PIN the board stays open for local demos.
    assert client.get("/api/orders").status_code == 200


def test_login_rate_limit(client):
    enable_pin()
    for _ in range(5):
        assert login(client, "111111").status_code == 401

    limited = login(client, "111111")
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"


def test_qr_image_requires_login(client, make_table):
    table = make_table()
    enable_pin()

    assert client.get(f"/api/tables/{table.code}/qr.png").status_code == 401
    login(client)
    assert client.get(f"/api/tables/{table.code}/qr.png").status_code == 200


def test_staff_websocket_requires_login(client):
    enable_pin()

    with client.websocket_connect("/ws/staff") as socket:
        message = socket.receive_json()
        assert message["event"] == "error"
        assert message["data"]["code"] == "STAFF_AUTH_REQUIRED"
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
        assert closed.value.code == 4401

    login(client)
    with client.websocket_connect("/ws/staff") as socket:
        welcome = socket.receive_json()
        assert welcome["event"] == "connected"
        assert welcome["data"]["channel"] == "staff"


def test_customer_endpoints_stay_public_with_pin(client, make_table, make_item):
    enable_pin()
    table = make_table()
    item = make_item()

    assert client.get("/api/menu/items").status_code == 200
    assert client.get(f"/t/{table.code}", follow_redirects=False).status_code == 303
    assert client.get("/api/session").status_code == 200
    assert (
        client.post(
            "/api/orders",
            json={"items": [{"menu_item_id": item.id, "quantity": 1}]},
        ).status_code
        == 201
    )
