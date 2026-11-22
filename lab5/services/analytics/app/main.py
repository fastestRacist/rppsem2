import asyncio
import json
import logging
from contextlib import asynccontextmanager

import aio_pika
from fastapi import FastAPI, HTTPException

from .config import EVENTS_EXCHANGE, QUEUE_NAME, RABBITMQ_URL
from .stats import AnalyticsStore

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("loyalty.analytics")
store = AnalyticsStore()


async def consume_forever(queue: aio_pika.abc.AbstractQueue) -> None:
    while True:
        try:
            async with queue.iterator() as messages:
                async for message in messages:
                    async with message.process(requeue=True):
                        event = json.loads(message.body.decode("utf-8"))
                        store.record_event(event)
                        logger.info(
                            "Событие %s учтено для магазина %s",
                            event["operation_id"],
                            event["store_id"],
                        )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Ошибка фонового потребителя analytics")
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
    task = asyncio.create_task(consume_forever(queue), name="analytics-consumer")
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
    title="Loyalty Analytics",
    description="Сбор статистики бонусной программы по магазинам.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/stores")
async def get_stores():
    return store.all_stores()


@app.get("/stores/{store_id}")
async def get_store(store_id: str):
    result = store.get_store(store_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")
    return result


@app.get("/stats")
async def get_stats():
    return store.stats()
