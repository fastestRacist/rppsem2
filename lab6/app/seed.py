import asyncio
from decimal import Decimal
from sqlalchemy import select, func
from . import db, services

async def seed():
    await db.init_db()
    async with db.Session.begin() as session:
        if await session.scalar(select(func.count()).select_from(db.Restaurant)):
            print('База уже содержит рестораны; заполнение пропущено.')
            return
        for i in range(1, 6):
            session.add(db.Restaurant(id=i, name=f'Ресторан {i}',
                                      address=f'Улица Центральная, {i}'))
        await session.flush()
        for i in range(1, 51):
            session.add(db.Dish(id=i, restaurant_id=(i-1)//10+1,
                name=f'Блюдо {i}', price=Decimal(100 + i*10)))
    # По 20 заказов каждого состояния, по две позиции в заказе.
    for i in range(100):
        restaurant = i % 5 + 1
        first = (restaurant-1)*10 + 1
        order = await services.create_order(restaurant, f'Клиент {i+1}',
            f'Улица Мира, {i+1}', [(first, 1), (first+1, 2)])
        target = (i // 5) % 5
        if target == 4:
            await services.cancel(order.id, 'Изменились планы')
        elif target >= 1:
            await services.accept(order.id)
            if target >= 2:
                await services.mark_ready(order.id)
            if target == 3:
                await services.mark_delivered(order.id)
    print('Создано 5 ресторанов, 50 блюд, 100 заказов.')

async def main():
    try:
        await seed()
    finally:
        await db.engine.dispose()

if __name__ == '__main__':
    asyncio.run(main())
