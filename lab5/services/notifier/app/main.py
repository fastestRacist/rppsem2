import asyncio
import json
import logging
from contextlib import asynccontextmanager

import aio_pika
from fastapi import FastAPI, Query

from .config import (
    EVENTS_EXCHANGE,
    MAX_DELAY_MS,
    MIN_DELAY_MS,
    QUEUE_NAME,
    RABBITMQ_URL,
    UNSUBSCRIBED,
)
from .core import NotificationStore

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("loyalty.notifier")
store = NotificationStore(
    unsubscribed=UNSUBSCRIBED,
    min_delay_ms=MIN_DELAY_MS,
    max_delay_ms=MAX_DELAY_MS,
)


async def consume_forever(queue: aio_pika.abc.AbstractQueue) -> None:
    while True:
        try:
            async with queue.iterator() as messages:
                async for message in messages:
                    async with message.process(requeue=True):
                        event = json.loads(message.body.decode("utf-8"))
                        await store.handle_event(event)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Ошибка фоновой обработки должна попасть в журнал; повторяем
            # чтение после короткой паузы, не блокируя HTTP-маршруты.
            logger.exception("Ошибка фонового потребителя notifier")
            await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(app: FastAPI):
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    channel = await connection.channel()
    exchange = await channel.declare_exchange(
        EVENTS_EXCHANGE, aio_pika.ExchangeType.FANOUT, durable=True
    )
    queue = await channel.declare_queue(
        QUEUE_NAME,
        durable=True,
        arguments={"x-queue-type": "quorum"},
    )
    await queue.bind(exchange)
    task = asyncio.create_task(consume_forever(queue), name="notifier-consumer")
    app.state.rabbit_connection = connection
    app.state.consumer_task = task
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        await connection.close()


app = FastAPI(
    title="Loyalty Notifier",
    description="Фоновая отправка уведомлений по событиям бонусной программы.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/notifications")
async def get_notifications(customer_id: str = Query(...)):
    return store.for_customer(customer_id)


@app.get("/stats")
async def get_stats():
    return store.stats()
