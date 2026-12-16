# ADA Corporation Pvt. Ltd. — QR Cafe Ordering

ADA Corporation Pvt. Ltd.'s cafe ordering app for a single laptop server: guests
scan a table QR code, order from their phone without creating an account, and
staff manage a live kitchen board. Prices are in **Nepali rupees (NPR, shown as
Rs)**.

Built with **FastAPI**, **SQLAlchemy 2.0**, **SQLite**, **native WebSockets** and
plain HTML/CSS/JavaScript (no build step).

## Features

- Table QR codes: scanning opens the menu with the table already attached.
- In-page QR scanner on the customer menu: live camera preview on HTTPS, and a
  camera-photo fallback on the plain-HTTP LAN address, plus manual code entry.
- No customer accounts: an 8-hour table-session cookie remembers the table and
  optional first name.
- One phone = one session, so guests only see their own orders; staff sees all
  orders under the same table.
- Live staff board with table filter, one-click status updates, chime and
  desktop notifications for new orders.
- Customer live tracker, “Your orders” list, own-order cancellation, and a
  “Notify me when ready” browser alert.
- Shared 6-digit **staff PIN** protects the board, staff APIs and WebSockets.
- Printable QR sheet for every table (`/staff/tables`).
- Menu, pricing, snapshots, order lifecycle and error handling as before.
- NPR demo menu: 19 items across 5 categories, 8 seeded tables.
- Swagger UI at `/docs`, 81 automated tests including WebSockets.

## Quick start

Requires Python 3.11+ (developed on 3.13).

```powershell
# Windows PowerShell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# edit .env and set STAFF_PIN + SECRET_KEY
uvicorn app.main:app --host 0.0.0.0 --reload
```

```bash
# macOS / Linux
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env and set STAFF_PIN + SECRET_KEY
uvicorn app.main:app --host 0.0.0.0 --reload
```

Then open:

| URL | What it is |
| --- | --- |
| http://127.0.0.1:8000/ | Customer menu, cart and live tracker |
| http://127.0.0.1:8000/staff/login | Staff PIN login |
| http://127.0.0.1:8000/staff | Live order board |
| http://127.0.0.1:8000/staff/tables | Printable table QR codes |
| http://127.0.0.1:8000/docs | Swagger UI |
| http://127.0.0.1:8000/api/health | Health check |

The first start creates `cafe.db`, seeds 19 NPR-priced menu items and 8 tables.
The demo PIN is whatever you put in `.env` (`STAFF_PIN`); there is no built-in
default when it is unset — the board is open in that case, for local demos only.

## Run from your phone (laptop as server)

The laptop runs the server; phones open it over Wi-Fi.

1. Double-click **`start_server.bat`** (or run `.\run_server.ps1`). It binds to
   `0.0.0.0`, sets `PUBLIC_BASE_URL` for QR codes, and prints:

   ```
   On your phone:   http://192.168.1.5:8000
   ```

2. Log in to `/staff` on the laptop with the PIN from `.env`.
3. Open **`/staff/tables`**, click **Print QR cards**, and put one on each table.
4. Scan a table QR with a phone camera — the menu opens with “Table 4” already
   shown, and no login is requested. Alternatively, tap **Scan QR** on the menu
   page: browsers on plain `http://<lan-ip>` cannot show a live preview, so the
   scanner opens the phone camera to take a photo of the card, or you can type
   the table code printed under the QR. On HTTPS (or `localhost`) the scanner
   uses a live camera preview automatically.
5. Place an order. It appears on the staff board instantly with the table
   number, and the staff laptop chimes.

To stop the server, double-click `stop_server.bat` (or `stop_server.bat 8080`).

### If the phone cannot connect

- **Firewall:** allow Python on Private networks (Administrator PowerShell):

  ```powershell
  New-NetFirewallRule -DisplayName "Cafe app (TCP 8000)" `
    -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
  ```

- **Wrong address:** use the laptop's Wi-Fi IPv4 (`ipconfig`), never `localhost`
  on the phone.
- **Guest Wi-Fi / AP isolation** blocks device-to-device traffic. Use the normal
  network or Windows Mobile Hotspot.
- **QR printed earlier stops working** after the laptop IP changes. Reserve a
  fixed IP (DHCP reservation) or reprint from `/staff/tables`; the page shows
  the exact URL encoded in each QR.

> **Security:** the staff PIN protects management screens, but the menu and table
> ordering are intentionally public. Use this on a trusted cafe network; do not
> expose port 8000 to the internet.

## How table sessions work

- `/t/{code}` sets an `HttpOnly` cookie (`cafe_table`) valid for 8 hours.
- Orders created with that cookie get `table_id`, `table_session_id` and the
  table label from the server; a client cannot spoof another table.
- The cookie is per phone. Two phones at Table 4 have separate order lists, but
  staff sees both under Table 4.
- Staff can close a table's open sessions from `/staff/tables` (e.g. shift change).
- No account, password, phone number or email is stored. Only an optional name.

## Staff PIN and notifications

- Set `STAFF_PIN` (6 digits recommended) and `SECRET_KEY` in `.env`.
- Login lasts 12 hours in a signed cookie; there is a Log out button.
- Wrong attempts are limited (5 per minute per IP).
- On the board, click **Enable alerts** once. New orders then trigger a chime,
  a desktop notification and a `(n) Staff board` title badge.
- Alerts require the board tab to remain open. Closed-browser push would need
  HTTPS + a service worker and is not included.
- Customers can tap **Notify me when ready** in the tracker. On iPhone, browser
  notifications need iOS 16.4+ and “Add to Home Screen”; the in-page tracker
  always works without notifications.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

81 tests run against an in-memory SQLite database: menu, pricing, lifecycle,
table sessions, QR/scan, PIN auth, WebSocket isolation, notifications payloads.

Coverage:

```bash
python -m pytest --cov=app --cov-report=term-missing
```

## API overview

Full details with examples are in [`docs/DESIGN.md`](docs/DESIGN.md) and at
`/docs`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | API + database health |
| GET/POST | `/api/menu/categories` | List / create categories |
| GET/POST | `/api/menu/items` | List / create items |
| GET/PATCH | `/api/menu/items/{id}` | Item detail / staff update |
| POST | `/api/orders` | Place an order (table from session) |
| GET | `/api/orders` | Staff board (status/table/date) |
| GET | `/api/orders/{number}` | Order detail + history |
| PATCH | `/api/orders/{number}/status` | Staff status change |
| POST | `/api/orders/{number}/cancel` | Customer cancels own table order |
| GET/PATCH | `/api/session` | Current table session / name |
| GET | `/t/{table_code}` | QR landing, sets the table cookie |
| GET/POST | `/api/tables` | Staff list / add tables |
| PATCH | `/api/tables/{code}` | Rename, activate or deactivate |
| POST | `/api/tables/{code}/clear` | Close open sessions at a table |
| GET | `/api/tables/{code}/qr.png` | QR PNG |
| POST | `/api/staff/login` | PIN login |
| POST | `/api/staff/logout` | Clear staff session |
| WS | `/ws/staff` | New orders + status changes |
| WS | `/ws/session` | Live updates for the phone's table session |
| WS | `/ws/orders/{number}` | Live tracking for one order |

### WebSocket events

Every frame is `{"event": "...", "data": {...}}`.

| Event | Channel | When |
| --- | --- | --- |
| `connected` | all | Immediately after connecting |
| `order.created` | staff + that table session | Order placed |
| `order.status_changed` | staff + session + order channel | Status changes |
| `error` | staff/session | Auth or session expired (close code 4401) |

## Configuration

Copy `.env.example` to `.env`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./cafe.db` | Any SQLAlchemy URL |
| `CORS_ORIGINS` | `*` | Comma separated allowed origins |
| `AUTO_SEED` | `true` | Seed menu + tables when empty |
| `STAFF_PIN` | empty | Shared staff PIN; empty disables auth |
| `SECRET_KEY` | dev value | Signs the staff session cookie |
| `PUBLIC_BASE_URL` | empty | Base URL inside QR codes; empty auto-detects LAN IP |
| `STAFF_SESSION_HOURS` | `12` | Staff login lifetime |
| `TABLE_SESSION_HOURS` | `8` | Customer table session lifetime |

## Project layout

```
app/
  main.py           FastAPI app, middleware, pages, lifespan
  config.py         Settings from environment / .env
  database.py       Engine, session factory, Base
  models/           menu, order, table/session models
  schemas/          Pydantic request/response models
  services/         business logic, table sessions, QR, WebSockets
  api/routes/       health, menu, orders, session, tables, auth, ws
  static/           customer, staff, QR, login pages; CSS and JS
  seed.py           NPR demo menu and 8 tables
tests/              menu, orders, transitions, sessions, tables, auth, websockets
docs/DESIGN.md      architecture, schema, API, lifecycle, testing
run_server.ps1      start on 0.0.0.0, print phone URL, set QR base
start_server.bat    double-click launcher
stop_server.ps1     stop the server on a port
stop_server.bat     double-click launcher
```

## Design notes

- **Server-side pricing.** Clients send item ids + quantities; totals are read
  from the database. Prices are snapshotted on each order line.
- **Table from the session.** When a QR session exists, `table_number` in the
  request body is ignored; the table comes from the server session.
- **QR codes are opaque.** `/t/{code}` uses a random 6-character code rather
  than a guessable table number. The staff QR page also prints the code for
  manual entry.
- **In-page scanning** uses the vendored [jsQR](https://github.com/cozmo/jsQR)
  decoder (Apache-2.0). Live `getUserMedia` preview requires a secure context
  (`https://` or `localhost`); on the LAN HTTP address the scanner falls back to
  the phone camera's photo capture, which works without HTTPS.
- **Status changes stay guarded.** Only allowed transitions succeed, using an
  atomic compare-and-set, with a history row and live broadcasts.
- **SQLite is deliberate** for a single laptop demo. Point `DATABASE_URL` at
  PostgreSQL and add a driver to move later.
- **NPR everywhere in the UI** (`Rs 180.00`); the API uses plain numbers and has
  no currency conversion.

## Limitations

- Single server process: the WebSocket registry is in memory.
- Printed QR codes depend on the laptop's Wi-Fi IP.
- Live camera preview in the in-page scanner requires HTTPS; the HTTP LAN
  address uses photo capture or manual table-code entry.
- Staff notifications need the board tab open; customer ready alerts need the
  phone page open (and an installed PWA on older iOS).
- No payments, printing, inventory or customer accounts.

---

© 2026 ADA Corporation Pvt. Ltd. All rights reserved.
