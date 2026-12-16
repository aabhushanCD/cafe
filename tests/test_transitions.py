"""Order lifecycle and status transition tests."""

import pytest


def new_order(client, make_item):
    item = make_item(name="Latte", price="3.00")
    response = client.post(
        "/api/orders",
        json={"items": [{"menu_item_id": item.id, "quantity": 1}]},
    )
    assert response.status_code == 201
    return response.json()


def move_to(client, order_number, statuses):
    response = None
    for status in statuses:
        response = client.patch(
            f"/api/orders/{order_number}/status", json={"status": status}
        )
        assert response.status_code == 200, response.text
    return response


def order_at(client, make_item, status):
    order = new_order(client, make_item)
    if status == "PENDING":
        return order
    if status == "CANCELLED":
        client.patch(
            f"/api/orders/{order['order_number']}/status", json={"status": "CANCELLED"}
        )
        return order
    path = {
        "PREPARING": ["PREPARING"],
        "READY": ["PREPARING", "READY"],
        "COMPLETED": ["PREPARING", "READY", "COMPLETED"],
    }[status]
    move_to(client, order["order_number"], path)
    return order


def test_full_happy_path(client, make_item):
    order = new_order(client, make_item)
    number = order["order_number"]

    for status in ["PREPARING", "READY", "COMPLETED"]:
        response = client.patch(f"/api/orders/{number}/status", json={"status": status})
        assert response.status_code == 200
        assert response.json()["status"] == status

    detail = client.get(f"/api/orders/{number}").json()
    timeline = [entry["to_status"] for entry in detail["status_history"]]
    assert timeline == ["PENDING", "PREPARING", "READY", "COMPLETED"]
    assert detail["updated_at"] >= detail["created_at"]


@pytest.mark.parametrize(
    ("start", "target"),
    [
        ("PENDING", "PREPARING"),
        ("PENDING", "CANCELLED"),
        ("PREPARING", "READY"),
        ("PREPARING", "CANCELLED"),
        ("READY", "COMPLETED"),
        ("READY", "CANCELLED"),
    ],
)
def test_allowed_transitions(client, make_item, start, target):
    order = order_at(client, make_item, start)
    response = client.patch(
        f"/api/orders/{order['order_number']}/status", json={"status": target}
    )
    assert response.status_code == 200
    assert response.json()["status"] == target


@pytest.mark.parametrize(
    ("start", "target"),
    [
        ("PENDING", "READY"),
        ("PENDING", "COMPLETED"),
        ("PREPARING", "COMPLETED"),
        ("PREPARING", "PENDING"),
        ("READY", "PENDING"),
        ("READY", "PREPARING"),
        ("COMPLETED", "PENDING"),
        ("COMPLETED", "CANCELLED"),
        ("CANCELLED", "PENDING"),
        ("CANCELLED", "PREPARING"),
    ],
)
def test_forbidden_transitions(client, make_item, start, target):
    order = order_at(client, make_item, start)
    response = client.patch(
        f"/api/orders/{order['order_number']}/status", json={"status": target}
    )
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "INVALID_STATUS_TRANSITION"
    assert target not in error["details"]["allowed"]


def test_same_status_is_idempotent_noop(client, make_item):
    order = order_at(client, make_item, "PREPARING")
    response = client.patch(
        f"/api/orders/{order['order_number']}/status", json={"status": "PREPARING"}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "PREPARING"
    # No duplicate history row was written.
    assert len(response.json()["status_history"]) == 2


def test_transition_on_missing_order(client):
    response = client.patch(
        "/api/orders/ORD-99999/status", json={"status": "PREPARING"}
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ORDER_NOT_FOUND"


def test_unknown_status_value_is_validation_error(client, make_item):
    order = new_order(client, make_item)
    response = client.patch(
        f"/api/orders/{order['order_number']}/status", json={"status": "COOKING"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_cancelled_order_is_terminal(client, make_item):
    order = order_at(client, make_item, "CANCELLED")
    response = client.patch(
        f"/api/orders/{order['order_number']}/status", json={"status": "PREPARING"}
    )
    assert response.status_code == 409
    assert response.json()["error"]["details"]["allowed"] == []
