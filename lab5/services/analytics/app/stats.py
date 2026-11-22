from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class StoreStats:
    store_id: str
    accepted_purchase: int = 0
    accepted_return: int = 0
    accepted_redeem: int = 0
    rejected_operations: int = 0
    points_awarded: int = 0
    points_returned: int = 0
    points_redeemed: int = 0

    def record(self, event: dict[str, Any]) -> None:
        if event["status"] == "rejected":
            self.rejected_operations += 1
            return

        delta = int(event["points_delta"])
        operation_type = event["type"]
        if operation_type == "purchase":
            self.accepted_purchase += 1
            self.points_awarded += max(delta, 0)
        elif operation_type == "return":
            self.accepted_return += 1
            self.points_returned += abs(delta)
        elif operation_type == "redeem":
            self.accepted_redeem += 1
            self.points_redeemed += abs(delta)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class AnalyticsStore:
    """Агрегаты статистики хранятся только в памяти процесса."""

    def __init__(self) -> None:
        self.events_received = 0
        self.stores: dict[str, StoreStats] = {}

    def record_event(self, event: dict[str, Any]) -> None:
        self.events_received += 1
        store_id = event["store_id"]
        stats = self.stores.setdefault(store_id, StoreStats(store_id=store_id))
        stats.record(event)

    def all_stores(self) -> list[dict[str, Any]]:
        return [self.stores[key].as_dict() for key in sorted(self.stores)]

    def get_store(self, store_id: str) -> dict[str, Any] | None:
        stats = self.stores.get(store_id)
        return stats.as_dict() if stats is not None else None

    def stats(self) -> dict[str, int]:
        return {"events_received": self.events_received}
