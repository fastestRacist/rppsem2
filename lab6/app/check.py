"""Проверки на чистой заполненной базе; запуск python -m app.check."""
import asyncio
import json
from sqlalchemy import event
from . import db
from .graphql import schema, make_context

QUERY_A = '''query A($status: OrderStatus) {
  orders(status: $status) {
    id status total customerName
    restaurant { name }
    items { quantity price dish { name } }
  }
}'''

async def execute(query, variables=None, batched=True, show=True):
    result = await schema.execute(query, variable_values=variables,
                                  context_value=make_context(batched))
    output = {'data': result.data}
    if result.errors:
        output['errors'] = [e.formatted for e in result.errors]
    if show:
        print(query, variables, json.dumps(output, ensure_ascii=False, indent=2))
    return result

async def benchmark():
    # Считаем фактически выполненные SELECT (не BEGIN/ROLLBACK).
    count = 0
    def counter(conn, cursor, statement, params, context, executemany):
        nonlocal count
        if statement.lstrip().upper().startswith('SELECT'):
            count += 1
    event.listen(db.engine.sync_engine, 'before_cursor_execute', counter)
    try:
        for status in ('CANCELLED', 'READY', None):
            counts = []
            for batched in (False, True):
                count = 0
                r = await execute(QUERY_A, {'status': status}, batched, False)
                assert not r.errors, r.errors
                counts.append(count)
            n = len(r.data['orders'])
            print('SQL:', status, n, *counts)
            assert counts == [1+4*n, 4], counts
    finally:
        event.remove(db.engine.sync_engine, 'before_cursor_execute', counter)

DETAIL = '''query { order(id: "1") {
  id status total createdAt customerName deliveryAddress cancelReason
  restaurant { id name address dishes { id name price } }
  items { quantity price amount dish { id name price } }
} }'''
ACCEPTED = '{ orders(status: ACCEPTED) { id status total } }'
CREATE = '''mutation Create($dish: ID!) {
  createOrder(input: {restaurantId: "1", customerName: "Тест",
    deliveryAddress: "Мира, 1", items: [{dishId: $dish, quantity: 2}]}) {
    id status total
  }
}'''

async def checks():
    assert not (await execute(DETAIL)).errors
    assert not (await execute(ACCEPTED)).errors
    created = await execute(CREATE, {'dish': '1'})
    id = created.data['createOrder']['id']
    # Подключаем подписку и читаем каждое событие после мутации.
    stream = await schema.subscribe('''subscription S($id: ID!) {
      orderStatusChanged(orderId: $id) { id status }
    }''', variable_values={'id': id}, context_value=make_context())
    try:
        first = await asyncio.wait_for(anext(stream), 5)
        print('SUB:', first.data)
        assert first.data['orderStatusChanged']['status'] == 'CREATED'
        for mutation, status in [('acceptOrder', 'ACCEPTED'),
                                 ('markOrderReady', 'READY'),
                                 ('markOrderDelivered', 'DELIVERED')]:
            r = await execute(f'mutation {{ {mutation}(id: "{id}") {{ id status }} }}')
            assert r.data[mutation]['status'] == status
            item = await asyncio.wait_for(anext(stream), 5)
            print('SUB:', item.data)
            assert item.data['orderStatusChanged']['status'] == status
        try:
            await asyncio.wait_for(anext(stream), 5)
        except StopAsyncIteration:
            print('SUB: completed')
        else:
            raise AssertionError('Подписка не завершилась')
    finally:
        await stream.aclose()
    r = await execute(CREATE, {'dish': '11'})
    assert r.errors[0].extensions['code'] == 'VALIDATION_ERROR'
    r = await execute(CREATE, {'dish': '1'})
    id = r.data['createOrder']['id']
    await execute(f'mutation {{ cancelOrder(id: "{id}", reason: "Отмена") {{ id status }} }}')
    r = await execute(f'mutation {{ acceptOrder(id: "{id}") {{ id status }} }}')
    assert r.errors[0].extensions['code'] == 'TRANSITION_NOT_ALLOWED'
    r = await execute(f'{{ order(id: "{id}") {{ id status }} }}')
    assert r.data['order']['status'] == 'CANCELLED'
    r = await execute('mutation { acceptOrder(id: "999999") { id status } }')
    assert r.errors[0].extensions['code'] == 'NOT_FOUND'

async def main():
    try:
        await benchmark()
        await checks()
    finally:
        await db.engine.dispose()

if __name__ == '__main__':
    asyncio.run(main())
