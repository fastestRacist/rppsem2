from decimal import Decimal
from sqlalchemy import select
from . import db, events
from .db import OrderStatus as S

class NotFound(Exception):
    pass

class TransitionNotAllowed(Exception):
    pass

class OrderValidationError(Exception):
    pass

async def create_order(restaurant_id, customer_name, delivery_address, items):
    # Проверяем входные данные до записи заказа.
    if not 1 <= len(items) <= 10:
        raise OrderValidationError('От 1 до 10 позиций')
    if not customer_name.strip() or len(customer_name) > 200:
        raise OrderValidationError('Некорректное имя клиента')
    if not delivery_address.strip() or len(delivery_address) > 300:
        raise OrderValidationError('Некорректный адрес доставки')
    async with db.Session.begin() as session:
        if await session.get(db.Restaurant, restaurant_id) is None:
            raise NotFound('Ресторан не найден')
        order = db.Order(restaurant_id=restaurant_id,
            customer_name=customer_name, delivery_address=delivery_address,
            status=S.CREATED.value, total=Decimal('0.00'), cancel_reason=None)
        session.add(order)
        await session.flush()
        for dish_id, quantity in items:
            if not 1 <= quantity <= 20:
                raise OrderValidationError('От 1 до 20 порций')
            dish = await session.get(db.Dish, dish_id)
            if dish is None:
                raise NotFound('Блюдо не найдено')
            if dish.restaurant_id != restaurant_id:
                raise OrderValidationError('Блюдо другого ресторана')
            # Цена фиксируется на момент создания заказа.
            session.add(db.OrderItem(order_id=order.id, dish_id=dish_id,
                                     quantity=quantity, price=dish.price))
            order.total += dish.price * quantity
    events.publish(events.OrderStatusChanged(order.id, S.CREATED))
    return order

# Конечный автомат: только переходы из таблицы 3.
TRANSITIONS = {
    'accept': ({S.CREATED}, S.ACCEPTED),
    'mark_ready': ({S.ACCEPTED}, S.READY),
    'mark_delivered': ({S.READY}, S.DELIVERED),
    'cancel': ({S.CREATED, S.ACCEPTED}, S.CANCELLED),
}

async def _transition(id, action, reason=None):
    async with db.Session.begin() as session:
        # Блокируем строку до завершения транзакции.
        order = await session.scalar(select(db.Order).where(
            db.Order.id == id).with_for_update())
        if order is None:
            raise NotFound('Заказ не найден')
        allowed, target = TRANSITIONS[action]
        if S(order.status) not in allowed:
            raise TransitionNotAllowed(
                f'Событие {action} недопустимо в состоянии {order.status}')
        if action == 'cancel':
            if reason is None or not 3 <= len(reason.strip()) <= 200:
                raise OrderValidationError('Причина: от 3 до 200 символов')
            order.cancel_reason = reason.strip()
        order.status = target.value
    # Публикуем только после успешного commit.
    events.publish(events.OrderStatusChanged(id, target))
    return order

async def accept(id):
    return await _transition(id, 'accept')

async def mark_ready(id):
    return await _transition(id, 'mark_ready')

async def mark_delivered(id):
    return await _transition(id, 'mark_delivered')

async def cancel(id, reason):
    return await _transition(id, 'cancel', reason)
