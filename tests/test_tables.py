"""Table management and QR code tests."""

from app.config import settings
from app.services import table_service


def test_create_and_list_tables(client):
    created = client.post("/api/tables", json={"label": "Table 9"})
    assert created.status_code == 201
    body = created.json()
    assert body["label"] == "Table 9"
    assert body["is_active"] is True
    assert body["scan_url"].endswith(f"/t/{body['code']}")

    listing = client.get("/api/tables").json()
    assert len(listing) == 1
    assert listing[0]["code"] == body["code"]


def test_qr_png_encodes_public_base_url(client, make_table, monkeypatch):
    monkeypatch.setattr(settings, "public_base_url", "http://192.168.1.5:8000")
    table = make_table()

    assert table_service.scan_url(table.code) == (
        f"http://192.168.1.5:8000/t/{table.code}"
    )

    response = client.get(f"/api/tables/{table.code}/qr.png")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG")
    assert len(response.content) > 200


def test_qr_for_unknown_table(client):
    response = client.get("/api/tables/nope/qr.png")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "TABLE_NOT_FOUND"


def test_table_can_be_renamed_and_deactivated(client, make_table):
    table = make_table()
    response = client.patch(
        f"/api/tables/{table.code}",
        json={"label": "Window table", "is_active": False},
    )
    assert response.status_code == 200
    assert response.json()["label"] == "Window table"
    assert response.json()["is_active"] is False

    scan = client.get(f"/t/{table.code}", follow_redirects=False)
    assert scan.status_code == 404
    assert "Table QR not recognized" in scan.text


def test_unknown_scan_code_returns_friendly_page(client):
    response = client.get("/t/doesnotexist")
    assert response.status_code == 404
    assert "Table QR not recognized" in response.text


def test_clear_sessions_closes_phone_sessions(client, make_table):
    table = make_table()
    client.get(f"/t/{table.code}", follow_redirects=False)
    assert client.get("/api/session").json()["active"] is True

    cleared = client.post(f"/api/tables/{table.code}/clear")
    assert cleared.status_code == 200
    assert cleared.json()["closed_sessions"] == 1

    session = client.get("/api/session").json()
    assert session["active"] is False
    assert session["expired"] is True
