"""WebSocket tests: staff feed and customer tracking channels."""


def create_order(client, item, **extra):
    response = client.post(
        "/api/orders",
        json={"items": [{"menu_item_id": item.id, "quantity": 1}], **extra},
    )
    assert response.status_code == 201
    return response.json()


def set_status(client, order_number, status):
    return client.patch(f"/api/orders/{order_number}/status", json={"status": status})


def test_staff_receives_welcome_new_order_and_status_change(client, make_item):
    item = make_item()

    with client.websocket_connect("/ws/staff") as socket:
        welcome = socket.receive_json()
        assert welcome == {"event": "connected", "data": {"channel": "staff"}}

        order = create_order(client, item, table_number="T-02")
        created = socket.receive_json()
        assert created["event"] == "order.created"
        assert created["data"]["order_number"] == order["order_number"]
        assert created["data"]["status"] == "PENDING"
        assert created["data"]["table_number"] == "T-02"
        assert created["data"]["item_count"] == 1

        assert set_status(client, order["order_number"], "PREPARING").status_code == 200
        changed = socket.receive_json()
        assert changed["event"] == "order.status_changed"
        assert changed["data"]["order_number"] == order["order_number"]
        assert changed["data"]["status"] == "PREPARING"
        assert changed["data"]["previous_status"] == "PENDING"


def test_two_staff_sockets_both_receive_events(client, make_item):
    item = make_item()

    with client.websocket_connect("/ws/staff") as first:
        first.receive_json()
        with client.websocket_connect("/ws/staff") as second:
            second.receive_json()

            order = create_order(client, item)
            assert first.receive_json()["data"]["order_number"] == order["order_number"]
            assert second.receive_json()["data"]["order_number"] == order["order_number"]


def test_customer_socket_receives_only_its_order(client, make_item):
    item = make_item()
    tracked = create_order(client, item)
    other = create_order(client, item)

    with client.websocket_connect(f"/ws/orders/{tracked['order_number']}") as socket:
        welcome = socket.receive_json()
        assert welcome["data"]["order_number"] == tracked["order_number"]

        # A different order changing must not notify this customer.
        assert set_status(client, other["order_number"], "PREPARING").status_code == 200
        # The next message on this socket must therefore be about its own order.
        assert set_status(client, tracked["order_number"], "PREPARING").status_code == 200

        event = socket.receive_json()
        assert event["event"] == "order.status_changed"
        assert event["data"]["order_number"] == tracked["order_number"]
        assert event["data"]["status"] == "PREPARING"


def test_customer_receives_ready_and_cancelled(client, make_item):
    item = make_item()
    order = create_order(client, item)
    number = order["order_number"]

    with client.websocket_connect(f"/ws/orders/{number.lower()}") as socket:
        socket.receive_json()  # welcome
        set_status(client, number, "PREPARING")
        socket.receive_json()
        set_status(client, number, "READY")
        ready = socket.receive_json()
        assert ready["data"]["status"] == "READY"

        set_status(client, number, "CANCELLED")
        cancelled = socket.receive_json()
        assert cancelled["data"]["status"] == "CANCELLED"


def test_noop_status_change_does_not_broadcast(client, make_item):
    item = make_item()
    order = create_order(client, item)
    number = order["order_number"]

    with client.websocket_connect("/ws/staff") as socket:
        socket.receive_json()  # welcome
        assert set_status(client, number, "PREPARING").status_code == 200
        assert socket.receive_json()["data"]["status"] == "PREPARING"

        assert set_status(client, number, "PREPARING").status_code == 200
        # Verify the next real event is the one after the no-op, proving the
        # no-op produced no message in between.
        assert set_status(client, number, "READY").status_code == 200
        assert socket.receive_json()["data"]["status"] == "READY"


def test_disconnect_removes_staff_socket(client, make_item):
    item = make_item()
    with client.websocket_connect("/ws/staff") as socket:
        socket.receive_json()

    # Closing the context disconnects; a later order must still succeed.
    response = client.post(
        "/api/orders",
        json={"items": [{"menu_item_id": item.id, "quantity": 1}]},
    )
    assert response.status_code == 201


def test_customer_socket_survives_unknown_order_number(client):
    with client.websocket_connect("/ws/orders/ORD-99999") as socket:
        welcome = socket.receive_json()
        assert welcome["event"] == "connected"
        assert welcome["data"]["order_number"] == "ORD-99999"
        socket.close()

    assert client.get("/api/orders/ORD-99999").status_code == 404


def test_table_session_socket_receives_own_events(client, make_table, make_item):
    table = make_table(label="Table 5")
    item = make_item()
    client.get(f"/t/{table.code}", follow_redirects=False)
    token = client.cookies.get("cafe_table")

    headers = {"cookie": f"cafe_table={token}"}
    with client.websocket_connect("/ws/session", headers=headers) as socket:
        welcome = socket.receive_json()
        assert welcome["data"]["table"] == "Table 5"

        order = client.post(
            "/api/orders",
            json={"items": [{"menu_item_id": item.id, "quantity": 1}]},
        ).json()

        created = socket.receive_json()
        assert created["event"] == "order.created"
        assert created["data"]["order_number"] == order["order_number"]

        client.patch(
            f"/api/orders/{order['order_number']}/status",
            json={"status": "PREPARING"},
        )
        changed = socket.receive_json()
        assert changed["event"] == "order.status_changed"
        assert changed["data"]["status"] == "PREPARING"


def test_table_session_socket_rejects_unknown_session(client):
    headers = {"cookie": "cafe_table=not-a-real-token"}
    with client.websocket_connect("/ws/session", headers=headers) as socket:
        error = socket.receive_json()
        assert error["event"] == "error"
        assert error["data"]["code"] == "TABLE_SESSION_EXPIRED"
        socket.close()
