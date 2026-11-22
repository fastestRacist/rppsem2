import aio_pika

from .config import EXCHANGE_NAME, QUEUE_NAME, ROUTING_KEY


async def declare_topology(channel: aio_pika.abc.AbstractChannel):
    exchange = await channel.declare_exchange(
        EXCHANGE_NAME, aio_pika.ExchangeType.DIRECT, durable=True
    )
    queue = await channel.declare_queue(
        QUEUE_NAME,
        durable=True,
        arguments={"x-queue-type": "quorum"},
    )
    await queue.bind(exchange, routing_key=ROUTING_KEY)
    return exchange
