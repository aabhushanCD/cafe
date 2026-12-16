"""Staff table management and QR code images."""

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import require_staff
from app.database import get_db
from app.schemas.common import ErrorResponse
from app.schemas.table import TableCreate, TableRead, TableUpdate
from app.services import table_service

router = APIRouter(
    prefix="/tables",
    tags=["Tables"],
    dependencies=[Depends(require_staff)],
)


def _to_read(table, request: Request) -> TableRead:
    return TableRead(
        id=table.id,
        code=table.code,
        label=table.label,
        is_active=table.is_active,
        scan_url=table_service.scan_url(table.code, request),
    )


@router.get("", response_model=list[TableRead], summary="List tables and QR URLs")
def list_tables(request: Request, db: Session = Depends(get_db)):
    return [_to_read(table, request) for table in table_service.list_tables(db)]


@router.post(
    "",
    response_model=TableRead,
    status_code=201,
    summary="Add a table",
)
def create_table(
    payload: TableCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    table = table_service.create_table(db, payload)
    return _to_read(table, request)


@router.patch(
    "/{code}",
    response_model=TableRead,
    summary="Rename or deactivate a table",
    responses={404: {"model": ErrorResponse}},
)
def update_table(
    code: str,
    payload: TableUpdate,
    request: Request,
    db: Session = Depends(get_db),
):
    table = table_service.update_table(db, code, payload)
    return _to_read(table, request)


@router.post(
    "/{code}/clear",
    summary="Close all open phone sessions at a table",
    responses={404: {"model": ErrorResponse}},
)
def clear_table(code: str, db: Session = Depends(get_db)):
    closed = table_service.clear_table_sessions(db, code)
    return {"closed_sessions": closed}


@router.get(
    "/{code}/qr.png",
    summary="QR code PNG that opens this table's menu",
    responses={404: {"model": ErrorResponse}},
)
def table_qr(code: str, request: Request, db: Session = Depends(get_db)):
    table = table_service.get_table_any(db, code)
    url = table_service.scan_url(table.code, request)
    return Response(
        content=table_service.qr_png(url),
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )
