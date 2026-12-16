"""FastAPI application entrypoint."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.api.deps import staff_logged_in
from app.api.routes import auth, health, menu, orders, session, tables, ws
from app.config import settings
from app.error_handlers import register_error_handlers
from app.seed import create_tables, seed_demo_data

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("cafe")

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_tables()
    if settings.auto_seed and seed_demo_data():
        logger.info("Seeded demo menu and tables.")
    if settings.staff_pin and settings.secret_key == "dev-secret-change-me":
        logger.warning("Using the default SECRET_KEY; set SECRET_KEY in .env.")
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    summary="QR table ordering for ADA Corporation Pvt. Ltd., with live kitchen status.",
    description=(
        "ADA Corporation Pvt. Ltd. cafe ordering system built with FastAPI, "
        "SQLAlchemy and SQLite.\n\n"
        "* **/api/menu** - browse and manage menu items (NPR prices)\n"
        "* **/api/orders** - place, list and progress orders\n"
        "* **/api/tables** - staff table management and QR codes\n"
        "* **/api/session** - the customer's anonymous table session\n"
        "* **/ws/staff** - live feed of new orders and status changes\n"
        "* **/ws/session** - live updates for one table session\n"
        "* **/ws/orders/{order_number}** - live tracking for one order\n\n"
        "Customers scan a table QR code; no account is needed. Staff log in "
        "with a shared PIN. Prices are always calculated on the server."
    ),
    lifespan=lifespan,
    openapi_tags=[
        {"name": "Health", "description": "Service liveness."},
        {"name": "Menu", "description": "Categories and menu items (NPR)."},
        {"name": "Orders", "description": "Order placement and lifecycle."},
        {"name": "Tables", "description": "Dining tables, QR codes and sessions."},
        {"name": "Sessions", "description": "Anonymous per-phone table sessions."},
        {"name": "Staff auth", "description": "Shared-PIN staff login."},
        {"name": "Realtime", "description": "WebSocket notification channels."},
    ],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie="cafe_staff",
    max_age=settings.staff_session_hours * 3600,
    same_site="lax",
)

register_error_handlers(app)

app.include_router(health.router, prefix="/api")
app.include_router(menu.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(session.router)
app.include_router(tables.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(session.scan_router)
app.include_router(ws.router)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def customer_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/staff/login", include_in_schema=False)
def staff_login_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "login.html")


@app.get("/staff", include_in_schema=False)
def staff_page(request: Request):
    if not staff_logged_in(request):
        return RedirectResponse("/staff/login", status_code=303)
    return FileResponse(STATIC_DIR / "staff.html")


@app.get("/staff/tables", include_in_schema=False)
def staff_tables_page(request: Request):
    if not staff_logged_in(request):
        return RedirectResponse("/staff/login", status_code=303)
    return FileResponse(STATIC_DIR / "tables.html")
