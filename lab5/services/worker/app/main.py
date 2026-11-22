import asyncio
import json
import logging

import aio_pika

from .config import (
    ANALYTICS_QUEUE,
    EVENTS_EXCHANGE,
    NOTIFIER_QUEUE,
    OPERATIONS_EXCHANGE,
    OPERATIONS_QUEUE,
    OPERATIONS_ROUTING_KEY,
    RABBITMQ_URL,
)
from .db import create_tables, engine
from .processor import process_operation

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("loyalty.worker")


async def declare_topology(channel: aio_pika.abc.AbstractChannel):
    direct_exchange = await channel.declare_exchange(
        OPERATIONS_EXCHANGE, aio_pika.ExchangeType.DIRECT, durable=True
    )
    operations_queue = await channel.declare_queue(
        OPERATIONS_QUEUE,
        durable=True,
        arguments={"x-queue-type": "quorum"},
    )
    await operations_queue.bind(
        direct_exchange, routing_key=OPERATIONS_ROUTING_KEY
    )

    fanout_exchange = await channel.declare_exchange(
        EVENTS_EXCHANGE, aio_pika.ExchangeType.FANOUT, durable=True
    )
    for queue_name in (NOTIFIER_QUEUE, ANALYTICS_QUEUE):
        queue = await channel.declare_queue(
            queue_name,
            durable=True,
            arguments={"x-queue-type": "quorum"},
        )
        await queue.bind(fanout_exchange)

    return operations_queue, fanout_exchange


async def consume_operations(
    queue: aio_pika.abc.AbstractQueue,
    events_exchange: aio_pika.abc.AbstractExchange,
) -> None:
    async with queue.iterator() as messages:
        async for message in messages:
            try:
                # При исключении сообщение возвращается в очередь. ACK происходит
                # только после COMMIT транзакции и publisher confirm события.
                async with message.process(requeue=True):
                    operation = json.loads(message.body.decode("utf-8"))
                    event = await process_operation(operation)
                    outgoing = aio_pika.Message(
                        body=json.dumps(event, ensure_ascii=False).encode("utf-8"),
                        content_type="application/json",
                        message_id=event["operation_id"],
                        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    )
                    await events_exchange.publish(
                        outgoing,
                        routing_key="",
                        mandatory=True,
                    )
                    logger.info(
                        "Операция %s обработана: %s, delta=%s, balance=%s",
                        event["operation_id"],
                        event["status"],
                        event["points_delta"],
                        event["balance_after"],
                    )
            except asyncio.CancelledError:
                raise
            except Exception:
                # Фиксируем ошибку; сообщение уже отклонено с requeue=True.
                logger.exception("Ошибка обработки сообщения worker; повторная доставка")
                await asyncio.sleep(1)


async def main() -> None:
    # Таблицы создаёт worker через metadata.create_all.
    await create_tables()

    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    try:
        async with connection:
            channel = await connection.channel(
                publisher_confirms=True,
                on_return_raises=True,
            )
            await channel.set_qos(prefetch_count=1)
            operations_queue, events_exchange = await declare_topology(channel)
            logger.info("Worker запущен; ожидание операций")
            await consume_operations(operations_queue, events_exchange)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
