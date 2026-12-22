from datetime import datetime, timezone
from pathlib import Path
import logging
from typing import Annotated
from urllib.parse import unquote
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import service
from app.db import get_db
from app.errors import DomainError
from app.schemas import ActionInput, ActionOut, ErrorOut, HealthOut, HistoryOut, ListOut, RequestCreate, RequestOut, Status
from app.states import get_state

app = FastAPI(
    title="Курс · Корпоративное обучение", version="1.0.0", docs_url=None, redoc_url=None,
    description="Учебная модель согласования заявок. Роль задаётся X-Role, исполнитель — X-Actor.",
    responses={403: {"model": ErrorOut}, 404: {"model": ErrorOut},
               409: {"model": ErrorOut}, 422: {"model": ErrorOut}, 503: {"model": ErrorOut}},
)
Db = Annotated[Session, Depends(get_db)]
ROLES = {"employee", "manager", "hr", "center", "system"}
ITEMS = "/api/v1/training-requests"
STATIC = Path(__file__).parent / "static"


def error_response(status, code, detail):
    return JSONResponse(status_code=status, content={"error": code, "detail": detail})


@app.exception_handler(DomainError)
async def domain_error(_, exc):
    return error_response(exc.status_code, exc.error, exc.detail)


@app.exception_handler(RequestValidationError)
async def validation_error(_, exc):
    detail = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
    return error_response(422, "validation_error", detail)


@app.exception_handler(HTTPException)
async def http_error(_, exc):
    return error_response(exc.status_code, "http_error", str(exc.detail))


@app.exception_handler(IntegrityError)
async def integrity_error(_, exc):
    return error_response(409, "integrity_error", "Нарушено ограничение целостности данных")


@app.exception_handler(Exception)
async def unexpected_error(_, exc):
    logging.getLogger(__name__).exception("Unhandled server error", exc_info=exc)
    return error_response(500, "internal_error", "Внутренняя ошибка сервера")


@app.exception_handler(SQLAlchemyError)
async def database_error(_, exc):
    return error_response(503, "database_unavailable", "База данных недоступна")


def read_role(x_role: Annotated[str, Header(min_length=1, max_length=30)]):
    if x_role not in ROLES:
        raise DomainError(403, "forbidden", "Неизвестная роль")
    return x_role


def read_actor(x_actor: Annotated[str, Header(min_length=1, max_length=1024)]):
    x_actor = unquote(x_actor).strip()
    if not x_actor or len(x_actor) > 130:
        raise DomainError(422, "validation_error", "Укажите имя исполнителя")
    return x_actor.strip()


RoleDep = Annotated[str, Depends(read_role)]
ActorDep = Annotated[str, Depends(read_actor)]


@app.get("/health", response_model=HealthOut, tags=["Сервис"])
def health(db: Db):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "db": "ok"}


@app.post(ITEMS, status_code=201, response_model=RequestOut, tags=["Заявки"])
def create(data: RequestCreate, db: Db, role: RoleDep, actor: ActorDep):
    return service.create_request(db, data, role, actor)


@app.get(ITEMS, response_model=ListOut, tags=["Заявки"])
def listing(
    db: Db,
    status: Annotated[list[Status] | None, Query()] = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    department: Annotated[str | None, Query(max_length=130)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    if created_from and created_from.tzinfo is None:
        created_from = created_from.replace(tzinfo=timezone.utc)
    if created_to and created_to.tzinfo is None:
        created_to = created_to.replace(tzinfo=timezone.utc)
    if created_from and created_to:
        if created_from > created_to:
            raise DomainError(422, "invalid_dates", "Начальная дата позже конечной")
    return service.list_requests(db, status, created_from, created_to, department, limit, offset)


@app.get(ITEMS + "/{item_id}", response_model=RequestOut, tags=["Заявки"])
def detail(item_id: UUID, db: Db):
    return service.find_request(db, item_id)


@app.get(ITEMS + "/{item_id}/actions", response_model=list[ActionOut], tags=["Действия"])
def actions(item_id: UUID, db: Db, role: RoleDep):
    return get_state(service.find_request(db, item_id).status).available(role)


@app.post(ITEMS + "/{item_id}/actions/{action}", response_model=RequestOut, tags=["Действия"])
def action(item_id: UUID, action: str, payload: ActionInput, db: Db, role: RoleDep, actor: ActorDep):
    return service.execute_action(db, item_id, action, role, actor, payload)


@app.get(ITEMS + "/{item_id}/history", response_model=list[HistoryOut], tags=["Заявки"])
def history(item_id: UUID, db: Db):
    return service.history(db, item_id)


@app.get("/docs", include_in_schema=False)
def swagger():
    return get_swagger_ui_html(
        openapi_url=app.openapi_url, title="Курс — API",
        swagger_js_url="/static/vendor/swagger-ui-bundle.js",
        swagger_css_url="/static/vendor/swagger-ui.css",
        swagger_favicon_url="/static/favicon.svg",
    )


@app.get("/", include_in_schema=False)
def home(request: Request):
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
