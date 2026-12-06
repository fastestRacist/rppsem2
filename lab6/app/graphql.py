import logging
from datetime import datetime
from decimal import Decimal
from collections.abc import AsyncGenerator
import strawberry
from strawberry.dataloader import DataLoader
from strawberry.types import Info
from graphql import GraphQLError
from . import db, services, events

OrderStatus = strawberry.enum(db.OrderStatus)

# Преобразуем ошибки бизнес-слоя, не раскрывая внутренние ошибки.
def convert_error(exc):
    codes = {services.NotFound: 'NOT_FOUND',
             services.TransitionNotAllowed: 'TRANSITION_NOT_ALLOWED',
             services.OrderValidationError: 'VALIDATION_ERROR'}
    for cls, code in codes.items():
        if isinstance(exc, cls):
            return GraphQLError(str(exc), extensions={'code': code})
    logging.exception('Ошибка приложения')
    return GraphQLError('Internal error', extensions={'code': 'INTERNAL_ERROR'})

async def guarded(fn, *args):
    try:
        return await fn(*args)
    except Exception as exc:
        raise convert_error(exc) from exc

def parse_id(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        raise GraphQLError('Некорректный идентификатор',
                           extensions={'code': 'VALIDATION_ERROR'})

# Загрузчики сохраняют порядок ключей; отсутствующие записи дают None / [].
async def load_restaurants(keys):
    rows = await db.get_restaurants(keys)
    return [rows.get(key) for key in keys]

async def load_dishes(keys):
    rows = await db.get_dishes(keys)
    return [rows.get(key) for key in keys]

async def load_items(keys):
    rows = await db.get_items_by_orders(keys)
    return [rows.get(key, []) for key in keys]

def make_context(batched=True):
    return {'batched': batched,
            'restaurants': DataLoader(load_fn=load_restaurants),
            'dishes': DataLoader(load_fn=load_dishes),
            'items': DataLoader(load_fn=load_items)}

async def related(info, key, id, single):
    # Переключатель позволяет сравнить исходный и оптимизированный варианты.
    if info.context['batched']:
        return await guarded(info.context[key].load, id)
    return await guarded(single, id)

@strawberry.type
class Restaurant:
    id: strawberry.ID
    name: str
    address: str

    @strawberry.field
    async def dishes(self) -> list['Dish']:
        return [dish_type(row) for row in await guarded(db.list_dishes, int(self.id))]

@strawberry.type
class Dish:
    id: strawberry.ID
    name: str
    price: Decimal
    restaurant_id: strawberry.Private[int]

    @strawberry.field
    async def restaurant(self, info: Info) -> Restaurant:
        row = await related(info, 'restaurants', self.restaurant_id,
                            db.get_restaurant)
        return restaurant_type(row)

@strawberry.type
class OrderItem:
    dish_id: strawberry.Private[int]
    quantity: int
    price: Decimal

    @strawberry.field
    def amount(self) -> Decimal:
        return self.quantity * self.price

    @strawberry.field
    async def dish(self, info: Info) -> Dish:
        return dish_type(await related(info, 'dishes', self.dish_id, db.get_dish))

@strawberry.type
class Order:
    id: strawberry.ID
    status: OrderStatus
    total: Decimal
    created_at: datetime
    customer_name: str
    delivery_address: str
    cancel_reason: str | None
    restaurant_id: strawberry.Private[int]

    @strawberry.field
    async def restaurant(self, info: Info) -> Restaurant:
        return restaurant_type(await related(info, 'restaurants',
                               self.restaurant_id, db.get_restaurant))

    @strawberry.field
    async def items(self, info: Info) -> list[OrderItem]:
        rows = await related(info, 'items', int(self.id), db.get_items)
        return [OrderItem(dish_id=r.dish_id, quantity=r.quantity,
                          price=r.price) for r in rows]

# ORM-объекты преобразуются в типы GraphQL без SQL в адаптере.
def restaurant_type(r):
    return Restaurant(id=str(r.id), name=r.name, address=r.address)

def dish_type(r):
    return Dish(id=str(r.id), name=r.name, price=r.price,
                restaurant_id=r.restaurant_id)

def order_type(r):
    return Order(id=str(r.id), status=OrderStatus(r.status), total=r.total,
                 created_at=r.created_at, customer_name=r.customer_name,
                 delivery_address=r.delivery_address, cancel_reason=r.cancel_reason,
                 restaurant_id=r.restaurant_id)

@strawberry.type
class Query:
    @strawberry.field
    async def order(self, id: strawberry.ID) -> Order | None:
        row = await guarded(db.get_order, parse_id(id))
        return order_type(row) if row else None

    @strawberry.field
    async def orders(self, status: OrderStatus | None = None) -> list[Order]:
        return [order_type(r) for r in await guarded(db.list_orders, status)]

    @strawberry.field
    async def restaurants(self) -> list[Restaurant]:
        return [restaurant_type(r) for r in await guarded(db.list_restaurants)]

@strawberry.input
class OrderItemInput:
    dish_id: strawberry.ID
    quantity: int

@strawberry.input
class CreateOrderInput:
    restaurant_id: strawberry.ID
    customer_name: str
    delivery_address: str
    items: list[OrderItemInput]

@strawberry.type
class Mutation:
    @strawberry.mutation
    async def create_order(self, input: CreateOrderInput) -> Order | None:
        row = await guarded(services.create_order, parse_id(input.restaurant_id),
            input.customer_name, input.delivery_address,
            [(parse_id(i.dish_id), i.quantity) for i in input.items])
        return order_type(row)

    @strawberry.mutation
    async def accept_order(self, id: strawberry.ID) -> Order | None:
        return order_type(await guarded(services.accept, parse_id(id)))

    @strawberry.mutation
    async def mark_order_ready(self, id: strawberry.ID) -> Order | None:
        return order_type(await guarded(services.mark_ready, parse_id(id)))

    @strawberry.mutation
    async def mark_order_delivered(self, id: strawberry.ID) -> Order | None:
        return order_type(await guarded(services.mark_delivered, parse_id(id)))

    @strawberry.mutation
    async def cancel_order(self, id: strawberry.ID, reason: str) -> Order | None:
        return order_type(await guarded(services.cancel, parse_id(id), reason))

@strawberry.type
class Subscription:
    @strawberry.subscription
    async def order_status_changed(self, info: Info, order_id: strawberry.ID
                                   ) -> AsyncGenerator[Order | None, None]:
        id = parse_id(order_id)
        queue = events.subscribe(id)
        terminal = {OrderStatus.DELIVERED, OrderStatus.CANCELLED}
        try:
            row = await guarded(db.get_order, id)
            if row is None:
                raise GraphQLError('Заказ не найден', extensions={'code': 'NOT_FOUND'})
            current = order_type(row)
            yield current
            while current.status not in terminal:
                event = await queue.get()
                if event.status == current.status:
                    continue
                row = await guarded(db.get_order, id)
                # Статус берём из события, чтобы не потерять быстрые переходы.
                current = order_type(row)
                current.status = event.status
                if event.status != OrderStatus.CANCELLED:
                    current.cancel_reason = None
                yield current
        finally:
            events.unsubscribe(id, queue)

schema = strawberry.Schema(query=Query, mutation=Mutation, subscription=Subscription)
