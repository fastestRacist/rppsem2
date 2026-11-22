"""Чистая доменная логика. Модуль не зависит от aio-pika и SQLAlchemy."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Mapping


@dataclass(frozen=True)
class PurchaseInfo:
    customer_id: str
    points_awarded: int


@dataclass(frozen=True)
class Decision:
    status: str
    points_delta: int
    balance_after: int
    reject_reason: str | None


def _rejected(balance: int, reason: str) -> Decision:
    return Decision(
        status="rejected",
        points_delta=0,
        balance_after=balance,
        reject_reason=reason,
    )


def calculate_operation(
    operation: Mapping[str, Any],
    *,
    balance: int,
    purchase: PurchaseInfo | None = None,
    duplicate_purchase: bool = False,
    already_returned: bool = False,
) -> Decision:
    """Рассчитать результат операции с учётом проверок из таблицы 3.

    Порядок проверок возврата и оплаты соответствует порядку причин отказа
    в методическом руководстве. Дата occurred_at не участвует в расчёте.
    """
    operation_type = operation["type"]

    if operation_type == "purchase":
        if duplicate_purchase:
            return _rejected(balance, "duplicate_purchase")
        amount = Decimal(str(operation["amount"]))
        awarded = int(amount * Decimal("0.05"))  # дробная часть отбрасывается
        delta = awarded
        return Decision("applied", delta, balance + delta, None)

    if operation_type == "return":
        # Порядок причин: purchase_not_found -> customer_mismatch -> already_returned.
        if purchase is None:
            return _rejected(balance, "purchase_not_found")
        if purchase.customer_id != operation["customer_id"]:
            return _rejected(balance, "customer_mismatch")
        if already_returned:
            return _rejected(balance, "already_returned")
        delta = -purchase.points_awarded
        return Decision("applied", delta, balance + delta, None)

    if operation_type == "redeem":
        amount = Decimal(str(operation["amount"]))
        points = int(operation["points"])
        # Сначала проверяется лимит 30%, затем достаточность баланса.
        if Decimal(points) > amount * Decimal("0.30"):
            return _rejected(balance, "limit_exceeded")
        if points > balance:
            return _rejected(balance, "insufficient_balance")
        delta = -points
        return Decision("applied", delta, balance + delta, None)

    raise ValueError(f"Неизвестный тип операции: {operation_type!r}")
