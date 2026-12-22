# Лабораторная работа №7. Масштабирование ПО

Проект реализует задания разделов I-VI методического руководства. Сервис запускается в трёх экземплярах, балансировщик использует Round Robin и проверку `/health`, счётчик посещений поддерживает хранение в памяти процесса и в PostgreSQL, периодическая задача использует транзакционную advisory lock.

## Состав проекта

- `app.py` — Flask-сервис: `/health`, `/process`, `/visits`; периодическая задача раз в 10 секунд.
- `load_balancer.py` — Flask-балансировщик: Round Robin, проверка экземпляров каждые 5 секунд и управление пулом.
- `Dockerfile` — образ экземпляра сервиса на `python:3.12-slim`.
- `Dockerfile.lb` — образ балансировщика на `python:3.12-slim`.
- `docker-compose.yml` — PostgreSQL, три экземпляра сервиса и балансировщик.
- `db/init.sql` — таблицы `counters` и `job_runs`.
- `scripts/` — сценарии проверок из методички.

## Требования

Для запуска Docker-варианта нужен установленный Docker Engine и Docker Compose. Для запуска демонстрационных Python-сценариев на хосте нужны Python 3.12 или новее и зависимости из `requirements.txt`.

## Раздел I. Запуск PostgreSQL

1. Создать файл `.env` на основе примера:

   ```bash
   cp .env.example .env
   ```

2. В `.env` оставить `COUNT_STORAGE=memory` для проверки первоначального варианта со счётчиком в памяти.
3. Запустить PostgreSQL и приложение:

   ```bash
   docker compose up --build -d
   ```

   Сервис PostgreSQL использует образ `postgres:16`. Таблицы создаются из `db/init.sql`. Приложения запускаются только после успешной проверки готовности PostgreSQL.

Посмотреть состояние контейнеров:

```bash
docker compose ps
```

После запуска дождаться, пока `GET /instances` покажет три состояния «доступен».

## Разделы II-III. Экземпляры сервиса и балансировщик

В Compose запускаются три экземпляра из одного Dockerfile:

| Контейнер | INSTANCE_ID | Внутренний порт |
|---|---|---:|
| `service1` | `instance-1` | 5001 |
| `service2` | `instance-2` | 5002 |
| `service3` | `instance-3` | 5003 |

Балансировщик доступен на `http://localhost:8000`. Экземпляры и PostgreSQL не публикуют порты на хост-машину.

Проверить состояние экземпляров:

```bash
python scripts/show_instances.py
```

Проверить распределение девяти запросов `GET /process`:

```bash
python scripts/check_round_robin.py
```

Сценарий выводит идентификатор экземпляра для каждого из девяти запросов, итоговое количество запросов по экземплярам и последовательность ответов. Номер экземпляра для запроса `n` определяется формулой `i = n mod k`, где `n` — номер запроса с нуля, а `k` — число экземпляров в активном пуле. При исключении экземпляра `k` уменьшается; после восстановления экземпляр снова участвует в циклическом переборе.

Фоновая проверка запущена в отдельном daemon-потоке. После проверки всех экземпляров поток делает паузу 5 секунд. Балансировщик запускается с `debug=False` и `use_reloader=False`, чтобы Flask не создавал второй поток при перезагрузке.

### Проверка отказа экземпляра

Остановить один экземпляр, например второй:

```bash
docker compose stop service2
```

Подождать не менее 6 секунд, пока завершится очередная фоновая проверка, и посмотреть состояния:

```bash
python scripts/show_instances.py
python scripts/check_round_robin.py
```

В ответах `/process` не должно быть `instance-2`. Восстановить экземпляр:

```bash
docker compose start service2
```

После очередной проверки `/instances` должен показать для `instance-2` состояние `доступен`, а балансировщик снова будет включать его в Round Robin.

### Управление пулом экземпляров

Добавить экземпляр запросом `POST /instances`:

```bash
curl -X POST http://localhost:8000/instances \
  -H "Content-Type: application/json" \
  -d '{"host":"service4","port":5004}'
```

Удалить экземпляр запросом `DELETE /instances/<host>:<port>`:

```bash
curl -X DELETE http://localhost:8000/instances/service4:5004
```

Получить список экземпляров и их состояния:

```bash
curl http://localhost:8000/instances
```

## Раздел IV. Перенос счётчика посещений в PostgreSQL

### Счётчик в памяти процесса

При `COUNT_STORAGE=memory` выполнить 30 запросов `POST /visits`, затем три запроса `GET /visits`:

```bash
python scripts/demo_visits.py
```

Сценарий выводит распределение 30 POST-запросов по экземплярам и значения счётчика с идентификаторами экземпляров для трёх GET-запросов. Счётчики хранятся отдельно в памяти каждого процесса.

### Счётчик в PostgreSQL

1. Изменить в `.env` значение:

   ```text
   COUNT_STORAGE=postgres
   ```

2. Пересоздать экземпляры сервиса, чтобы они получили новое значение переменной окружения:

   ```bash
   docker compose up -d --force-recreate service1 service2 service3
   ```

3. Обнулить общий счётчик:

   ```bash
   docker compose exec postgres psql -U lab7 -d lab7 -c "UPDATE counters SET value = 0 WHERE name = 'visits';"
   ```

4. Повторить 30 POST-запросов и три GET-запроса:

   ```bash
   python scripts/demo_visits.py
   ```

   Все три GET-ответа должны содержать значение `visits=30`, независимо от `instance_id`.

5. Перезапустить все экземпляры сервиса и проверить сохранение значения:

   ```bash
   docker compose restart service1 service2 service3
   ```

   Для проверки только сохранённого значения после перезапуска выполнить три GET-запроса:

   ```bash
   curl http://localhost:8000/visits
   curl http://localhost:8000/visits
   curl http://localhost:8000/visits
   ```

   Во всех ответах должно сохраниться предыдущее значение счётчика.

## Раздел V. Периодическая задача и advisory lock

Каждый экземпляр запускает фоновый поток. Поток вычисляет начало текущего 10-секундного интервала по формуле `slot = int(time.time()) // 10 * 10`, вызывает `pg_try_advisory_xact_lock(7001)`, проверяет наличие `slot` в `job_runs` и, если записи нет, добавляет запись с `instance_id` и `started_at`. Получение блокировки, проверка и запись выполняются в одной транзакции. При занятой блокировке экземпляр записывает сообщение о пропуске в журнал. Ключ блокировки имеет тип bigint; PostgreSQL хранит её на уровне сервера, поэтому она общая для всех экземпляров, подключённых к одной базе данных.

1. Убедиться, что в `.env` задано `COUNT_STORAGE=postgres`, затем запустить три экземпляра:

   ```bash
   docker compose up -d
   ```

2. Очистить таблицу перед отдельным двухминутным наблюдением:

   ```bash
   docker compose exec postgres psql -U lab7 -d lab7 -c "TRUNCATE TABLE job_runs;"
   ```

3. Дать приложению работать две минуты:

   ```bash
   sleep 120
   ```

4. Просмотреть записи:

   ```bash
   docker compose exec postgres psql -U lab7 -d lab7 -c "SELECT slot, COUNT(*) AS runs, MIN(instance_id) AS instance_id, MIN(started_at) AS started_at FROM job_runs GROUP BY slot ORDER BY slot;"
   ```

   Для каждого `slot` должна быть ровно одна запись (`runs = 1`). Поле `slot` имеет ограничение `UNIQUE`.

5. Узнать экземпляр, выполнивший последний запуск:

   ```bash
   docker compose exec postgres psql -U lab7 -d lab7 -c "SELECT slot, instance_id, started_at FROM job_runs ORDER BY slot DESC LIMIT 1;"
   ```

6. Остановить контейнер соответствующего экземпляра (`service1`, `service2` или `service3`). Например:

   ```bash
   docker compose stop service1
   ```

7. Через 20 секунд проверить новые записи:

   ```bash
   docker compose exec postgres psql -U lab7 -d lab7 -c "SELECT slot, instance_id, started_at FROM job_runs ORDER BY slot DESC LIMIT 5;"
   ```

   Следующие интервалы должны быть записаны другим работающим экземпляром.

### Проверка advisory lock в PostgreSQL

| Функция | Область действия | Поведение |
|---|---|---|
| `pg_advisory_lock(key)` | Сеанс | Ждёт освобождения блокировки. |
| `pg_try_advisory_lock(key)` | Сеанс | Сразу возвращает true или false. |
| `pg_advisory_unlock(key)` | Сеанс | Снимает блокировку сеанса. |
| `pg_advisory_xact_lock(key)` | Транзакция | Ждёт освобождения блокировки. |
| `pg_try_advisory_xact_lock(key)` | Транзакция | Сразу возвращает true или false. |

Транзакционная блокировка `pg_try_advisory_xact_lock` удерживается до `COMMIT` или `ROLLBACK` и снимается автоматически. Функция `pg_try_*` не ожидает освобождения блокировки: если ключ занят, экземпляр пропускает задачу. Блокировки уровня сеанса снимаются через `pg_advisory_unlock` или при закрытии соединения. При аварийном завершении процесса соединение закрывается, и PostgreSQL снимает его блокировки. Проверить поведение можно в двух сеансах `psql` к одной базе данных:

```sql
-- Сеанс 1
BEGIN;
SELECT pg_try_advisory_xact_lock(7001); -- true

-- Сеанс 2
SELECT pg_try_advisory_xact_lock(7001); -- false

-- Сеанс 1
COMMIT;

-- Сеанс 2
SELECT pg_try_advisory_xact_lock(7001); -- true
```

Текущие advisory-блокировки можно посмотреть так:

```sql
SELECT pid, objid, mode, granted
FROM pg_locks
WHERE locktype = 'advisory';
```

Для `pg_advisory_lock` / `pg_try_advisory_lock` блокировка действует в пределах сеанса и снимается через `pg_advisory_unlock` или при закрытии соединения. Для `pg_advisory_xact_lock` / `pg_try_advisory_xact_lock` блокировка действует в пределах транзакции и снимается при `COMMIT` или `ROLLBACK`.

## Раздел VI. Развёртывание в Docker

В `docker-compose.yml` описаны PostgreSQL `postgres:16`, три контейнера сервиса из одного образа `python:3.12-slim`, контейнер балансировщика из образа `python:3.12-slim`, проверка готовности PostgreSQL и зависимости экземпляров сервиса от его готовности. На хост-машину опубликован только порт балансировщика `8000`.

Запуск:

```bash
docker compose up --build -d
```

Остановка:

```bash
docker compose down
```

Остановка с удалением тома PostgreSQL (удалит сохранённые данные):

```bash
docker compose down -v
```

## Переменные окружения

| Переменная | Назначение | Значение по умолчанию |
|---|---|---|
| `INSTANCE_ID` | Идентификатор экземпляра | `instance-1` |
| `PORT` | Порт экземпляра или балансировщика | `5001` / `8000` |
| `COUNT_STORAGE` | Место хранения счётчика: `memory` или `postgres` | `memory` для локального запуска; `postgres` в Compose |
| `DB_HOST` | Адрес PostgreSQL | `localhost` |
| `DB_PORT` | Порт PostgreSQL | `5432` |
| `DB_NAME` | Имя базы данных | `lab7` |
| `DB_USER` | Пользователь PostgreSQL | `lab7` |
| `DB_PASSWORD` | Пароль PostgreSQL | `lab7` |
| `JOB_LOCK_KEY` | Общий ключ advisory lock | `7001` |

## Проверка маршрутов

| Метод и маршрут | Назначение |
|---|---|
| `GET /health` | Возвращает состояние экземпляра и его идентификатор |
| `GET /process` | Возвращает идентификатор экземпляра, обработавшего запрос |
| `POST /visits` | Увеличивает счётчик посещений на 1 |
| `GET /visits` | Возвращает значение счётчика и идентификатор экземпляра |
| `GET /instances` | Возвращает экземпляры балансировщика и их состояние |
| `POST /instances` | Добавляет экземпляр по параметрам `host`, `port` |
| `DELETE /instances/<host>:<port>` | Удаляет экземпляр из пула |
| остальные маршруты | Передаются активным экземплярам по Round Robin |

