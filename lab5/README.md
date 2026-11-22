# Лабораторная работа №5. Бонусная программа на RabbitMQ

Проект реализует задание методического руководства НГТУ «Организация взаимодействия микросервисов с помощью брокера сообщений» и использует дополнительный материал по RabbitMQ и `aio-pika`.

## Состав проекта

- `api` — FastAPI: проверка формата кассовой операции, публикация в RabbitMQ, чтение счетов и результатов из PostgreSQL.
- `worker` — асинхронный Python-процесс: доменный расчёт, транзакционная запись в PostgreSQL, публикация события после фиксации транзакции.
- `notifier` — FastAPI и фоновый consumer: формирование уведомлений, имитация отправки задержкой, хранение уведомлений в памяти.
- `analytics` — FastAPI и фоновый consumer: статистика по магазинам в памяти.
- `postgres` — `postgres:17`.
- `rabbitmq` — `rabbitmq:4-management`.

У каждого из четырёх микросервисов есть отдельный каталог, `Dockerfile` с двумя стадиями сборки и запуск от непривилегированного пользователя.

## Запуск

Требуются Docker Engine и Docker Compose Plugin.

```bash
cp .env.example .env
docker compose up --build
```

После запуска:

- API: <http://localhost:8000>
- API Swagger: <http://localhost:8000/docs>
- Notifier: <http://localhost:8001>
- Analytics: <http://localhost:8002>
- RabbitMQ Management: <http://localhost:15672>
- AMQP для клиента на хосте: `localhost:5672`

Учётные данные RabbitMQ по умолчанию из `.env.example`: `loyalty` / `loyalty_pass`. Учётные данные PostgreSQL: `loyalty` / `loyalty_pass`, база `loyalty`. Для реального использования значения необходимо заменить.

`api` запускается после того, как `worker` создаст таблицы и пройдёт healthcheck. `worker` запускается после готовности PostgreSQL и RabbitMQ. `postgres` и `rabbitmq` хранят данные в именованных томах `postgres_data` и `rabbitmq_data`.

Остановка:

```bash
docker compose down
```

Для удаления также данных БД и брокера (операция необратима):

```bash
docker compose down -v
```

## Пример работы API

Покупка:

```bash
curl -i -X POST http://localhost:8000/operations \
  -H 'Content-Type: application/json' \
  -d '{
    "operation_id": "S12-K03-000154",
    "type": "purchase",
    "customer_id": "C1042",
    "store_id": "S12",
    "check_number": "S12-000154",
    "amount": "2490.00",
    "occurred_at": "2026-11-10T14:32:05+07:00"
  }'
```

Ожидается `202 Accepted` с `operation_id`. Этот ответ означает, что брокер подтвердил публикацию; он не означает, что worker уже завершил бизнес-обработку.

Получить результат обработки (до завершения worker будет `404`):

```bash
curl http://localhost:8000/operations/S12-K03-000154
```

Получить счёт и до 20 последних операций покупателя:

```bash
curl http://localhost:8000/accounts/C1042
```

Проверить API и зависимости:

```bash
curl http://localhost:8000/health
```

Возврат содержит обязательные общие поля и `type: "return"`; поля `amount` и `points` в запрос не включаются. `check_number` возврата — номер исходной покупки.

Оплата баллами содержит `type: "redeem"`, положительные `amount` и целое положительное `points`. Операция оплаты баллами передаётся отдельно от покупки и использует тот же `check_number` чека.

## Маршруты notifier

```bash
curl 'http://localhost:8001/notifications?customer_id=C1042'
curl http://localhost:8001/stats
```

`/stats` возвращает `events_received` и `notifications_sent`. Событие покупателя из `UNSUBSCRIBED` учитывается как полученное, но не увеличивает количество отправленных уведомлений. Переменная `UNSUBSCRIBED` задаётся через `.env` списком идентификаторов через запятую.

## Маршруты analytics

```bash
curl http://localhost:8002/stores
curl http://localhost:8002/stores/S12
curl http://localhost:8002/stats
```

В статистике магазина отдельно учитываются принятые покупки, возвраты и оплаты баллами, отклонённые операции, начисленные баллы, баллы, списанные при возвратах, и баллы, потраченные на оплату. Суммы баллов неотрицательны. Данные notifier и analytics находятся в памяти и теряются при перезапуске соответствующего сервиса.

## Топология RabbitMQ

| Обменник | Тип | Очередь | Тип очереди | Routing key |
|---|---|---|---|---|
| `loyalty` | direct | `operations` | quorum | `operation` |
| `loyalty.events` | fanout | `notifier.events` | quorum | не используется |
| `loyalty.events` | fanout | `analytics.events` | quorum | не используется |

Параметры объявлений одинаковы во всех сервисах, которые повторно объявляют одни и те же объекты. Worker объявляет обе очереди fanout до начала обработки операций, поэтому события не теряются из-за того, что подписчики ещё не запущены.

Проверить объекты через RabbitMQ Management или CLI:

```bash
docker compose exec rabbitmq rabbitmqctl list_exchanges name type durable
docker compose exec rabbitmq rabbitmqctl list_queues name arguments messages_ready messages_unacknowledged
docker compose exec rabbitmq rabbitmqctl list_bindings source_name destination_name routing_key
```

Проверки в панели управления: **Exchanges** — имена и типы `direct`/`fanout`; **Queues and Streams** — имена, quorum и Ready/Unacked; **Bindings** — ключ `operation` у direct и две отдельные привязки fanout.

## Надёжность обработки

1. API публикует постоянное сообщение (`delivery_mode=PERSISTENT`) с `message_id=operation_id`, `mandatory=True` и publisher confirms. Ошибка подтверждения или маршрутизации приводит к HTTP 503.
2. Worker использует `connect_robust`, `prefetch_count=1` и одну транзакцию БД на операцию.
3. После фиксации транзакции worker публикует постоянное событие в `loyalty.events` и ожидает publisher confirm.
4. Исходное сообщение подтверждается только после успешной публикации события. В случае ошибки оно возвращается в очередь.
5. Если исходное сообщение доставлено повторно после COMMIT, worker находит сохранённый `operation_id`, не меняет баланс повторно и повторяет публикацию сохранённого события.
6. Consumers notifier и analytics подтверждают сообщения после успешной обработки.

`publisher confirms` подтверждает публикацию от отправителя брокеру. `consumer ACK` подтверждает обработку сообщения потребителем. Это разные подтверждения.

## Доменная логика

- Покупка: `int(amount * 0.05)` баллов; дробная часть отбрасывается.
- Возврат: поиск принятой покупки, проверка покупателя, проверка отсутствия ранее принятого возврата; списываются все баллы исходной покупки. Баланс может стать отрицательным.
- Оплата баллами: сначала проверяется предел 30% суммы чека, затем достаточность баланса; списывается указанное число баллов.
- Последующие начисления увеличивают текущий баланс и тем самым погашают отрицательный остаток.
- Порядок обработки определяется очередью; `occurred_at` хранится, но не переупорядочивает операции.

Доменный модуль `services/worker/app/domain.py` не импортирует aio-pika или SQLAlchemy.

## Тесты

Локальные модульные тесты (не требуют работающего брокера и PostgreSQL):

```bash
python -m pip install pytest pydantic
pytest
```

Проверяются расчёт 5%, отбрасывание дробной части, причины отклонения и их порядок, отрицательный баланс, погашение долга последующими начислениями, проверка лимита оплаты, формат запроса API, формат уведомлений и агрегация статистики.

Интеграционная проверка полного стека выполняется после запуска Docker Compose: `GET /health`, публикация покупки, получение результата, проверка обеих fanout-очередей и вызов маршрутов notifier и analytics.

## Структура

```text
services/
  api/        Dockerfile, requirements.txt, app/
  worker/     Dockerfile, requirements.txt, app/
  notifier/   Dockerfile, requirements.txt, app/
  analytics/  Dockerfile, requirements.txt, app/
tests/        модульные тесты
.env.example
docker-compose.yml
README.md
```
