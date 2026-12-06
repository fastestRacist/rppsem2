import os
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from sqlalchemy import ForeignKey, Numeric, DateTime, String, select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class OrderStatus(str, Enum):
    CREATED = 'CREATED'
    ACCEPTED = 'ACCEPTED'
    READY = 'READY'
    DELIVERED = 'DELIVERED'
    CANCELLED = 'CANCELLED'

# Настройки подключения и журнал SQL.
engine = create_async_engine(os.getenv('DATABASE_URL',
    'postgresql+asyncpg://food:food@localhost:5432/food'), echo=True)
Session = async_sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class Restaurant(Base):
    __tablename__ = 'restaurants'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str] = mapped_column(String(300))

class Dish(Base):
    __tablename__ = 'dishes'
    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey('restaurants.id'))
    name: Mapped[str] = mapped_column(String(200))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))

class Order(Base):
    __tablename__ = 'orders'
    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey('restaurants.id'))
    customer_name: Mapped[str] = mapped_column(String(200))
    delivery_address: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20))
    cancel_reason: Mapped[str | None] = mapped_column(String(200))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc))

class OrderItem(Base):
    __tablename__ = 'order_items'
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'))
    dish_id: Mapped[int] = mapped_column(ForeignKey('dishes.id'))
    quantity: Mapped[int]
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

# Отдельная сессия для каждого чтения: безопасно для параллельных резолверов.
async def _one(model, id):
    async with Session() as session:
        return await session.get(model, id)

async def _many(statement):
    async with Session() as session:
        return list((await session.scalars(statement)).all())

async def get_restaurant(id):
    return await _one(Restaurant, id)

async def get_dish(id):
    return await _one(Dish, id)

async def get_order(id):
    return await _one(Order, id)

async def get_items(order_id):
    return await _many(select(OrderItem).where(
        OrderItem.order_id == order_id).order_by(OrderItem.id))

# Каждый пакет загружается одним SELECT.
async def get_restaurants(ids):
    rows = await _many(select(Restaurant).where(Restaurant.id.in_(ids)))
    return {row.id: row for row in rows}

async def get_dishes(ids):
    rows = await _many(select(Dish).where(Dish.id.in_(ids)))
    return {row.id: row for row in rows}

async def get_items_by_orders(order_ids):
    rows = await _many(select(OrderItem).where(
        OrderItem.order_id.in_(order_ids)).order_by(OrderItem.id))
    result = {key: [] for key in order_ids}
    for row in rows:
        result[row.order_id].append(row)
    return result

async def list_orders(status=None):
    stmt = select(Order)
    if status is not None:
        stmt = stmt.where(Order.status == status.value)
    return await _many(stmt.order_by(Order.created_at.desc(), Order.id.desc()))

async def list_restaurants():
    return await _many(select(Restaurant).order_by(Restaurant.id))

async def list_dishes(restaurant_id):
    return await _many(select(Dish).where(
        Dish.restaurant_id == restaurant_id).order_by(Dish.id))
