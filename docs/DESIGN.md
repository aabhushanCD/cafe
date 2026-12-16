# Design — ADA Corporation Pvt. Ltd. QR Cafe Ordering

How the app is put together: architecture, schema, table sessions, QR codes,
staff auth, API contracts, realtime, validation and testing.

Prices are in **Nepali rupees (NPR)** and rendered as `Rs 180.00` in the UI.

---

## 1. Goals and scope

1. A printed QR code on each table opens the menu with that table attached.
2. Customers order from their own phone with **no account or password**.
3. A short-lived cookie session lets one phone track and repeat orders.
4. Staff see every order instantly with the correct table number.
5. Staff alerts (chime + desktop notification) and customer “ready” alerts.
6. A shared PIN protects staff pages, staff APIs and staff WebSockets.
7. Beginner-sized code: no JWT, no OAuth, no customer table, no service worker.

**Out of scope:** payments, receipts, inventory, customer accounts, reservations,
multi-branch, closed-browser web push.

---

## 2. Architecture

```
 Customer phone                         Staff laptop
   │  scan /t/{code}                      │  PIN login
   ▼                                      ▼
┌──────────────────────────────────────────────────────────────┐
│ FastAPI                                                      │
│  SessionMiddleware  → signed staff cookie                    │
│  api/routes/*.py    → thin HTTP / WebSocket layer            │
│  schemas/*.py       → Pydantic validation & serialization    │
│  services/*.py      → pricing, tables, sessions, QR, rules   │
│         │                    │                               │
│         │                    └─> realtime.ConnectionManager  │
│  models/*.py        → SQLAlchemy ORM                         │
└────────────┬─────────────────────────────────────────────────┘
             ▼
        SQLite (cafe.db)
```

Rules that keep it simple:

- Routes validate, call one service and serialize; they never price orders or
  decide transitions.
- `app/error_handlers.py` is the only place domain errors become HTTP responses.
- Realtime events broadcast **after commit**, so nobody sees rolled-back state.
- The table always comes from the server-side session, never from request JSON.

---

## 3. Folder structure

```
app/
  main.py              app, middleware, pages, startup seeding
  config.py            settings from .env
  database.py          engine, SessionLocal, get_db, Base
  exceptions.py        AppError, NotFound, Conflict, Unauthorized, Forbidden
  error_handlers.py    JSON error envelope
  seed.py              NPR menu + 8 tables
  models/
    menu.py            Category, MenuItem
    order.py           Order, OrderItem, OrderStatusHistory
    table.py           Table, TableSession
  schemas/
    common.py          Money, UtcDateTime, Page, ErrorResponse
    menu.py            menu payloads
    order.py           order payloads (with table ref)
    table.py           table payloads
    session.py         SessionRead, GuestNameUpdate
    auth.py            StaffLogin
  services/
    menu_service.py
    order_service.py   pricing, lifecycle, table-session integration
    table_service.py   tables, sessions, QR PNG, LAN base URL
    realtime.py        staff / session / order channels
  api/
    deps.py            pagination, table session, staff guards
    routes/
      health.py  menu.py  orders.py  session.py  tables.py  auth.py  ws.py
  static/
    index.html  staff.html  tables.html  login.html
    css/app.css
    js/app.js  staff.js  tables.js  login.js
tests/                 menu, orders, transitions, sessions, tables, auth, ws
docs/DESIGN.md
```

---

## 4. Data model

```
tables 1 ── N table_sessions 1 ── N orders
   │                                  │
   └──────────── 1 ── N ──────────────┘
                         orders 1 ── N order_items
                         orders 1 ── N order_status_history
```

### `tables`

| Column | Type | Notes |
|---|---|---|
| `id` | integer PK | |
| `code` | varchar(16) | unique, random QR code (`at6hcb`) |
| `label` | varchar(30) | `Table 4` |
| `is_active` | boolean | inactive tables reject scans |
| `created_at` | timestamptz | |

### `table_sessions`

| Column | Type | Notes |
|---|---|---|
| `id` | integer PK | |
| `token` | varchar(64) | unique, random cookie value |
| `table_id` | FK → tables | `RESTRICT` |
| `guest_name` | varchar(80) | nullable, optional |
| `created_at` | timestamptz | |
| `last_seen_at` | timestamptz | refreshed on use |
| `closed_at` | timestamptz | nullable; staff “clear table” |

### `orders` (new columns in bold)

| Column | Type | Notes |
|---|---|---|
| `id` | integer PK | |
| `order_number` | varchar(20) | unique, `ORD-00001` |
| **`table_id`** | FK → tables | nullable for walk-ins |
| **`table_session_id`** | FK → table_sessions | nullable |
| `table_number` | varchar(10) | snapshot of the table label |
| `customer_name` | varchar(80) | snapshot of the optional name |
| `status` | varchar(20) | check constraint |
| `total_amount` | numeric(10,2) | server-computed, NPR |
| `created_at`, `updated_at` | timestamptz | |

Indexes: unique order number, `(status, created_at)`, `table_id`,
`table_session_id`.

`order_items` and `order_status_history` are unchanged: line names/prices are
snapshots, and history is append-only.

**Migration:** this version intentionally resets the demo SQLite file. Existing
`cafe.db` files are replaced with a fresh seed (menu + 8 tables) on first start.
Before real cafe data exists, add Alembic.

---

## 5. Table session lifecycle

```
scan /t/at6hcb
   │ table active?
   ▼
existing cookie valid + same table + < 8h old?
   ├─ yes → reuse, refresh last_seen_at
   └─ no  → create token, set cookie
   ▼
GET /api/session  → table, name, session orders
```

| Property | Value |
|---|---|
| Cookie | `cafe_table`, random 32-byte URL-safe token |
| Flags | `HttpOnly`, `SameSite=Lax`, `Path=/`, 8 h |
| Expiry | `closed_at` set or `last_seen_at` older than 8 h |
| Scope | one phone; two guests at a table get separate sessions |
| Ownership | orders store `table_session_id`; customers can only cancel their own |

- Scanning a **different** table replaces the cookie with a new session.
- An inactive table returns a friendly “QR not recognized” page.
- Staff can close all sessions at a table; the cookie is then reported expired
  and cleared on the next `/api/session` call.
- No personal data is required; the name is optional and only used on the board.

---

## 6. Order lifecycle (unchanged)

```
PENDING → PREPARING → READY → COMPLETED
   │          │          │
   └──────────┴──────────┴──→ CANCELLED
```

Allowed: PENDING→{PREPARING,CANCELLED}, PREPARING→{READY,CANCELLED},
READY→{COMPLETED,CANCELLED}; terminal states cannot change.

- Illegal target → 409 `INVALID_STATUS_TRANSITION` with allowed values.
- Same status → 200 no-op, no history row, no broadcast.
- Change is an atomic compare-and-set; a lost race → 409 `ORDER_STATUS_CHANGED`.
- Customers cancel through `POST /api/orders/{number}/cancel`, which checks that
  the order belongs to their table session. Staff use the status endpoint.
- A history row is written for every real change.

---

## 7. Staff authentication

- One shared PIN (`STAFF_PIN`, 6 digits recommended), no accounts.
- `POST /api/staff/login` compares with `secrets.compare_digest`, sets
  `staff_ok` in a signed Starlette session cookie (`cafe_staff`, 12 h).
- 5 failed attempts per minute per IP → 429 `TOO_MANY_ATTEMPTS`.
- If `STAFF_PIN` is empty, auth is disabled for local demos; the login endpoint
  returns 503 `STAFF_PIN_NOT_CONFIGURED`.
- Protected: `/staff`, `/staff/tables`, menu POST/PATCH, order list/status,
  table management/QR, `/ws/staff`.
- Public: customer menu/order/session endpoints, `/t/{code}`, order detail and
  the order/session WebSockets.

---

## 8. API

Base prefix `/api`; QR scan lives at `/t/{code}`. Errors share one envelope:

```json
{
  "error": {
    "code": "TABLE_SESSION_EXPIRED",
    "message": "Your table session has expired. Please scan the table QR code again.",
    "details": null
  }
}
```

Money is a JSON number (`180.0`); timestamps are ISO-8601 UTC with `Z`.

### Health

`GET /api/health` → `{"status":"ok","database":"ok"}` (503 if the DB fails).

### Menu

- `GET /api/menu/categories` → list
- `POST /api/menu/categories` → 201 (staff); 409 `CATEGORY_EXISTS`
- `GET /api/menu/items?category_id=&available_only=&search=&limit=&offset=`
  → `{items,total,limit,offset}`
- `GET /api/menu/items/{id}` → item / 404
- `POST /api/menu/items` → 201 (staff); 404 category, 422 validation
- `PATCH /api/menu/items/{id}` → 200 (staff); partial update

Item example (NPR):

```json
{
  "id": 3,
  "name": "Cappuccino",
  "description": "Espresso with steamed milk foam",
  "price": 180.0,
  "is_available": true,
  "category": { "id": 1, "name": "Coffee", "sort_order": 1 }
}
```

### QR scan and session

`GET /t/at6hcb` → `303 /` + `Set-Cookie: cafe_table=...` (404 HTML page for an
unknown/inactive code).

`GET /api/session` → 200 even without a cookie:

```json
{
  "active": true,
  "expired": false,
  "table": { "code": "at6hcb", "label": "Table 4" },
  "guest_name": "Aarav",
  "orders": [
    {
      "order_number": "ORD-00042",
      "status": "PREPARING",
      "total_amount": 520.0,
      "created_at": "2026-12-14T10:15:30Z"
    }
  ]
}
```

No cookie → `active:false`. Stale cookie → `active:false, expired:true` and the
cookie is deleted.

`PATCH /api/session` → `{"guest_name":"Aarav"}` (null clears it).

### Orders

`POST /api/orders` (public). With a table cookie, `table_number` is ignored:

```json
{
  "customer_name": "Aarav",
  "notes": "No sugar",
  "items": [
    { "menu_item_id": 3, "quantity": 2 },
    { "menu_item_id": 15, "quantity": 1 }
  ]
}
```

→ `201`:

```json
{
  "order_number": "ORD-00042",
  "status": "PENDING",
  "customer_name": "Aarav",
  "table_number": "Table 4",
  "table": { "code": "at6hcb", "label": "Table 4" },
  "items": [
    { "menu_item_id": 3, "name": "Cappuccino", "unit_price": 180.0,
      "quantity": 2, "line_total": 360.0 },
    { "menu_item_id": 15, "name": "Butter Croissant", "unit_price": 160.0,
      "quantity": 1, "line_total": 160.0 }
  ],
  "total_amount": 520.0,
  "created_at": "2026-12-14T10:15:30Z",
  "status_history": [
    { "from_status": null, "to_status": "PENDING", "changed_at": "..." }
  ]
}
```

Rules: duplicate item ids merge; unknown/unavailable items → 409 with details;
merged quantity above 50 → 409; empty list / bad quantity → 422; stale table
cookie → 401.

`GET /api/orders?status=&date=&table_id=&limit=&offset=` (staff) returns compact
rows including `items`, `item_count`, `table_number`, `table`, newest first.

`GET /api/orders/{number}` → full detail (public, so a tracker link works).

`PATCH /api/orders/{number}/status` (staff) → `{"status":"PREPARING"}` → full
order. Errors: 404, 409 invalid transition, 409 concurrent change, 422 bad value.

`POST /api/orders/{number}/cancel` (table session owner) → full cancelled order;
403 `ORDER_NOT_YOURS` for another session.

### Tables and QR (staff)

- `GET /api/tables` → `[{id,code,label,is_active,scan_url}]`
- `POST /api/tables` → `{"label":"Table 9"}` → 201 with generated code
- `PATCH /api/tables/{code}` → `{"label":"Window","is_active":false}`
- `POST /api/tables/{code}/clear` → `{"closed_sessions": 2}`
- `GET /api/tables/{code}/qr.png` → `image/png`, `Cache-Control: no-store`

### Staff auth

- `POST /api/staff/login` → `{"pin":"251492"}` → `{"ok":true}` + signed cookie
- `POST /api/staff/logout` → clears the session
- Wrong PIN → 401 `INVALID_PIN`; rate limit → 429; unconfigured → 503.

---

## 9. QR codes

- Generated server-side with **segno** (pure Python) as PNG.
- Content: `{PUBLIC_BASE_URL or detected LAN IP}/t/{code}`.
- Priority: `PUBLIC_BASE_URL` → non-local request host → laptop LAN IP detection
  → localhost fallback. The launcher sets `PUBLIC_BASE_URL` automatically.
- `/staff/tables` shows every table as a printable card with its QR, the exact
  encoded URL, the manual table code, and add/deactivate/clear-session controls.
- Print styles: navigation and forms hidden, two QR cards per row.

### In-page scanner

The customer menu includes a **Scan QR** prompt when no table session is active.
The scanner modal:

1. Uses a **live camera preview** (`getUserMedia` + jsQR) when the page is a
   secure context (`https://` or `localhost`).
2. Falls back to **camera photo capture** (`<input type="file" capture>`, decoded
   with jsQR) on plain-HTTP LAN addresses, where `getUserMedia` is blocked by
   browser security rules.
3. Accepts the **table code** printed under each QR for manual entry.

Decoded links are accepted only when their path matches `/t/{code}`, then the
browser navigates there and the server sets the table cookie. A photo/physical
camera flow means no table session is created until the scan succeeds.

Operational caveat: printed QRs encode the LAN address at print time. If the
laptop IP changes, reprint the cards or reserve a fixed IP.

---

## 10. Realtime and notifications

| Channel | Auth | Receives |
|---|---|---|
| `/ws/staff` | staff cookie (close 4401 otherwise) | all order events |
| `/ws/session` | `cafe_table` cookie | events for that session |
| `/ws/orders/{number}` | none | status changes for one order |

Events are `{"event", "data"}`: `connected`, `order.created`,
`order.status_changed` (includes `previous_status`), `error`.

Broadcast flow on order creation:

1. Commit.
2. `order.created` → staff.
3. `order.created` → session (other tabs of the same phone).

Status changes go to staff, the session, and the per-order channel.

**Staff alerting (browser, tab open):**

- “Enable alerts” requests Notification permission and unlocks Web Audio.
- New order → two-tone chime, desktop notification with table and total, toast,
  and `document.title = "(n) Staff board"` while orders are pending.
- Requires the tab to stay open; closed-browser push needs HTTPS + a service
  worker, which is out of scope.

**Customer ready alerts:** the tracker offers “Notify me when ready”. With
permission, a READY event shows a system notification and vibration. iOS needs
16.4+ and Add to Home Screen; the in-page tracker always works.

---

## 11. Front-end behaviour

### Customer `/`

- Table session loads first; active session shows a table chip, hides the manual
  table field, prefills the saved name and lists “Your orders”.
- Without a session, a “Scan QR” prompt opens the in-page scanner (live preview
  on HTTPS, camera-photo fallback over HTTP) with manual code entry.
- The fixed checkout bar (item count, total, Place order) stays visible on phone
  and desktop.
- After ordering, the tracker opens; the session WebSocket keeps every order and
  the tracker current.
- Cancellation is offered only for the phone's own session orders.
- All prices render as `Rs 123.00`.

### Staff `/staff`

- Redirects to `/staff/login` without a valid signed cookie.
- Four status columns plus cancelled list, table badge on each card, table filter,
  stats in NPR, logout, and alert controls.
- New orders arrive over `/ws/staff`; the board refreshes on every event.

### Staff `/staff/tables`

- QR print sheet, add form, activate/deactivate and clear-session actions.

---

## 12. Validation and error handling

| Situation | Result |
|---|---|
| Quantity outside 1–50, price ≤ 0, empty items, unknown fields | 422 `VALIDATION_ERROR` |
| Unknown/inactive QR code | 404 HTML page (scan) / 404 `TABLE_NOT_FOUND` (API) |
| Missing/expired table session on a session-only call | 401 `TABLE_SESSION_EXPIRED` |
| Order for another session | 403 `ORDER_NOT_YOURS` |
| Illegal status transition | 409 `INVALID_STATUS_TRANSITION` |
| Concurrent status update | 409 `ORDER_STATUS_CHANGED` |
| Duplicate category / unavailable item | 409 |
| Staff PIN missing/wrong/rate-limited | 503 / 401 / 429 |
| Staff API without cookie | 401 `STAFF_AUTH_REQUIRED` |

Mechanics: Pydantic `extra="forbid"`, money quantized to 2 decimals, `Decimal`
internally, one transaction per request, SQLite foreign keys enabled, QR code
lookup opaque, and a single envelope for domain/validation errors.

---

## 13. Testing

`python -m pytest` → **81 tests**.

- **Menu** — CRUD, filtering, search, pagination, validation.
- **Orders** — totals, snapshots, merging, unavailable/unknown items, lookup,
  listing, summary lines.
- **Transitions** — every allowed/forbidden edge, no-op, terminal states,
  history.
- **Sessions** — cookie scan/reuse, table inheritance, spoof rejection, saved
  name, phone isolation, expiry/close, own-order cancellation only.
- **Tables/QR** — create/list/rename/deactivate, PNG signature, scan URLs,
  friendly 404 page, clear sessions.
- **Auth** — guards on APIs/pages/QR/WebSocket, login/logout, rate limit,
  unconfigured PIN, public customer endpoints.
- **WebSockets** — staff create/status events, two staff sockets, per-order
  isolation, session channel events, expired-session rejection.

Manual pass: print QR → scan on phone → order → staff chime/notification →
advance status → customer ready alert.

---

## 14. Operations, limitations, future

- Single process: in-memory WebSocket registry, SQLite file.
- `start_server.bat` binds `0.0.0.0`, prints the LAN URL, sets
  `PUBLIC_BASE_URL`; `stop_server.bat` frees the port.
- Firewall rule for TCP 8000 on Private networks is required.
- Staff alerts need an open board tab; customer alerts need an open page.
- Printed QRs depend on the laptop IP; reserve an address or reprint.
- No HTTPS yet, so cookies are not `Secure`; fine for a trusted LAN.
- Future: PostgreSQL + Alembic, per-staff identities, web push over HTTPS,
  payment integration.

---

© 2026 ADA Corporation Pvt. Ltd. All rights reserved.
