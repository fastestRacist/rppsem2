from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from .db import SessionFactory
from .domain import PurchaseInfo, calculate_operation
from .models import Account, Operation


def event_from_row(row: Operation) -> dict[str, Any]:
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


async def process_operation(operation: dict[str, Any]) -> dict[str, Any]:
    """Обработать операцию в одной транзакции и вернуть сохранённое событие.

    Повторная доставка того же operation_id не меняет баланс повторно:
    возвращается ранее сохранённый результат, чтобы worker мог повторить
    публикацию события после сбоя между COMMIT и публикацией в RabbitMQ.
    """
    async with SessionFactory() as session:
        async with session.begin():
            existing = await session.get(Operation, operation["operation_id"])
            if existing is not None:
                return event_from_row(existing)

            # Создаём нулевой счёт при первой обработке операции, в том числе
            # если сама операция в дальнейшем будет отклонена.
            await session.execute(
                pg_insert(Account)
                .values(customer_id=operation["customer_id"], balance=0)
                .on_conflict_do_nothing(index_elements=[Account.customer_id])
            )
            account_result = await session.execute(
                select(Account)
                .where(Account.customer_id == operation["customer_id"])
                .with_for_update()
            )
            account = account_result.scalar_one()

            purchase_info = None
            duplicate_purchase = False
            already_returned = False
            if operation["type"] == "return":
                purchase_result = await session.execute(
                    select(Operation).where(
                        Operation.check_number == operation["check_number"],
                        Operation.operation_type == "purchase",
                        Operation.status == "applied",
                    )
                )
                original_purchase = purchase_result.scalar_one_or_none()
                if original_purchase is not None:
                    purchase_info = PurchaseInfo(
                        customer_id=original_purchase.customer_id,
                        points_awarded=original_purchase.points_delta,
                    )
                    returned_result = await session.execute(
                        select(Operation.operation_id)
                        .where(
                            Operation.check_number == operation["check_number"],
                            Operation.operation_type == "return",
                            Operation.status == "applied",
                        )
                        .limit(1)
                    )
                    already_returned = returned_result.scalar_one_or_none() is not None

            elif operation["type"] == "purchase":
                duplicate_result = await session.execute(
                    select(Operation.operation_id)
                    .where(
                        Operation.check_number == operation["check_number"],
                        Operation.operation_type == "purchase",
                        Operation.status == "applied",
                    )
                    .limit(1)
                )
                duplicate_purchase = duplicate_result.scalar_one_or_none() is not None

            decision = calculate_operation(
                operation,
                balance=account.balance,
                purchase=purchase_info,
                duplicate_purchase=duplicate_purchase,
                already_returned=already_returned,
            )
            processed_at = datetime.now(timezone.utc)
            account.balance = decision.balance_after
            row = Operation(
                operation_id=operation["operation_id"],
                operation_type=operation["type"],
                customer_id=operation["customer_id"],
                store_id=operation["store_id"],
                check_number=operation["check_number"],
                amount=operation.get("amount"),
                points_delta=decision.points_delta,
                balance_after=decision.balance_after,
                status=decision.status,
                reject_reason=decision.reject_reason,
                occurred_at=datetime.fromisoformat(operation["occurred_at"]),
                processed_at=processed_at,
            )
            session.add(row)
            await session.flush()

            # Не отдаём объект наружу до завершения session.begin(): контекст
            # сначала фиксирует транзакцию, а вызывающий код затем публикует event.
            event = event_from_row(row)

        return event
