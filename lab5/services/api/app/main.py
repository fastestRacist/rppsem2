import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime

import aio_pika
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from .config import EXCHANGE_NAME, RABBITMQ_URL, ROUTING_KEY
from .db import SessionFactory, engine
from .models import Account, Operation
from .rabbit import declare_topology
from .schemas import OperationIn

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("loyalty.api")


def event_from_row(row: Operation) -> dict:
    return {
        "operation_id": row.operation_id,
        "type": row.operation_type,
        "customer_id": row.customer_id,
        "store_id": row.store_id,
        "status": row.status,
        "points_delta": row.points_delta,
        "balance_after": row.balance_after,
        "reject_reason": row.reject_reason,
        "processed_at": row.processed_at.isoformat(),
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    channel = await connection.channel(
        publisher_confirms=True,
        on_return_raises=True,
    )
    exchange = await declare_topology(channel)
    app.state.rabbit_connection = connection
    app.state.rabbit_channel = channel
    app.state.exchange = exchange
    try:
        yield
    finally:
        await connection.close()
        await engine.dispose()


app = FastAPI(
    title="Loyalty API",
    description="Приём кассовых операций и чтение результатов бонусной программы.",
    version="1.0.0",
    lifespan=lifespan,
)


async def get_session():
    async with SessionFactory() as session:
        yield session


@app.post("/operations", status_code=status.HTTP_202_ACCEPTED)
async def submit_operation(payload: OperationIn, request: Request):
    message_body = payload.model_dump(mode="json", exclude_unset=True)
    message = aio_pika.Message(
        body=json.dumps(message_body, ensure_ascii=False).encode("utf-8"),
        content_type="application/json",
        message_id=payload.operation_id,
        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
    )
    try:
        # publisher_confirms + mandatory: сообщение должно быть подтверждено
        # брокером и маршрутизировано хотя бы в одну очередь.
        await request.app.state.exchange.publish(
            message,
            routing_key=ROUTING_KEY,
            mandatory=True,
        )
    except Exception as exc:
        logger.exception("Не удалось опубликовать операцию %s", payload.operation_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Брокер не подтвердил публикацию операции",
        ) from exc

    return {"operation_id": payload.operation_id}


@app.get("/operations/{operation_id}")
async def get_operation(
    operation_id: str,
    session: AsyncSession = Depends(get_session),
):
    row = await session.get(Operation, operation_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Операция ещё не обработана")
    return event_from_row(row)


@app.get("/accounts/{customer_id}")
async def get_account(
    customer_id: str,
    session: AsyncSession = Depends(get_session),
):
    account = await session.get(Account, customer_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Счёт покупателя не найден")

    result = await session.execute(
        select(Operation)
        .where(Operation.customer_id == customer_id)
        .order_by(Operation.processed_at.desc())
        .limit(20)
    )
    operations = [event_from_row(row) for row in result.scalars().all()]
    return {
        "customer_id": customer_id,
        "balance": account.balance,
        "operations": operations,
    }


@app.get("/health")
async def health(request: Request, response: Response):
    database_ok = False
    broker_ok = False
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        database_ok = True
    except Exception:
        logger.exception("Проверка PostgreSQL завершилась ошибкой")

    try:
        channel = request.app.state.rabbit_channel
        if channel.is_closed or request.app.state.rabbit_connection.is_closed:
            raise RuntimeError("RabbitMQ channel or connection is closed")
        await asyncio.wait_for(
            channel.get_exchange(EXCHANGE_NAME, ensure=True), timeout=2
        )
        broker_ok = True
    except Exception:
        logger.exception("Проверка RabbitMQ завершилась ошибкой")

    if not (database_ok and broker_ok):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ok" if database_ok and broker_ok else "unavailable",
        "database": database_ok,
        "rabbitmq": broker_ok,
    }
