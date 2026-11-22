import asyncio
import logging
import random
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger("loyalty.notifier")


def format_notification(event: dict[str, Any]) -> str:
    if event["status"] == "rejected":
        return f"Операция отклонена: {event['reject_reason']}"

    points = abs(int(event["points_delta"]))
    balance = int(event["balance_after"])
    if event["type"] == "purchase":
        return f"Начислено {points} баллов, баланс {balance}"
    return f"Списано {points} баллов, баланс {balance}"


class NotificationStore:
    """Хранилище уведомлений и счётчиков в памяти процесса."""

    def __init__(
        self,
        *,
        unsubscribed: set[str],
        min_delay_ms: int,
        max_delay_ms: int,
    ) -> None:
        self.unsubscribed = set(unsubscribed)
        self.min_delay_ms = min_delay_ms
        self.max_delay_ms = max_delay_ms
        self.events_received = 0
        self.notifications_sent = 0
        self.notifications: list[dict[str, Any]] = []

    async def handle_event(self, event: dict[str, Any]) -> None:
        self.events_received += 1
        customer_id = event["customer_id"]
        if customer_id in self.unsubscribed:
            logger.info(
                "Уведомление покупателю %s не отправлено: подписка отключена",
                customer_id,
            )
            return

        delay_ms = random.randint(self.min_delay_ms, self.max_delay_ms)
        await asyncio.sleep(delay_ms / 1000)
        notification = {
            "operation_id": event["operation_id"],
            "customer_id": customer_id,
            "message": format_notification(event),
            "sent_at": datetime.now(timezone.utc).isoformat(),
        }
        self.notifications.append(notification)
        self.notifications_sent += 1
        logger.info(
            "Уведомление покупателю %s: %s",
            customer_id,
            notification["message"],
        )

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        return [
            item for item in self.notifications if item["customer_id"] == customer_id
        ]

    def stats(self) -> dict[str, int]:
        return {
            "events_received": self.events_received,
            "notifications_sent": self.notifications_sent,
        }
