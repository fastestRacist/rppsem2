import asyncio
from collections import defaultdict
from dataclasses import dataclass
from .db import OrderStatus

@dataclass(frozen=True)
class OrderStatusChanged:
    order_id: int
    status: OrderStatus

# Для каждого клиента создаётся собственная очередь.
queues = defaultdict(set)

def subscribe(order_id):
    queue = asyncio.Queue()
    queues[order_id].add(queue)
    return queue

def unsubscribe(order_id, queue):
    if order_id in queues:
        queues[order_id].discard(queue)
        if not queues[order_id]:
            del queues[order_id]

def publish(event):
    for queue in tuple(queues.get(event.order_id, ())):
        queue.put_nowait(event)
