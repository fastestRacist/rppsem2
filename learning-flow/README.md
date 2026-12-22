# Курс — корпоративное обучение (РГЗ, вариант 10)

[![CI/CD](../../actions/workflows/pipeline.yml/badge.svg)](../../actions/workflows/pipeline.yml)

Учебное приложение НГТУ: Чинкевич К. А., Надршин Т. Р., ФБИ-32.
Согласование заявки на корпоративное обучение, проверки HR и учебного центра и фиксация прохождения курса. FastAPI, SQLAlchemy 2.x, PostgreSQL 16, Docker Compose, GitHub Actions.

## Запуск на Windows (основной, PostgreSQL 16)

1. Установить Docker Desktop и запустить его.
2. Распаковать проект. Двойным щелчком запустить `start.bat`, при первом запуске ввести локальный пароль БД из букв и цифр.
3. Открыть http://localhost:8000 (откроется автоматически). Swagger: http://localhost:8000/docs.
4. Для примеров после запуска выполнить `seed-demo.bat` (Python 3.12) или `docker compose exec app python -m scripts.seed_demo` с переменной BASE_URL=http://127.0.0.1:8000 по умолчанию. Заполнение происходит только если журнал пуст.
5. Остановка: `stop.bat` или `docker compose down`. Данные остаются в именованном томе.

В терминале вместо BAT: создать локальный файл .env со строкой `POSTGRES_PASSWORD=<ваш_пароль>` (он игнорируется Git); выполнить `docker compose up -d --build`. Нельзя публиковать файл .env. Для удаления учебных данных и тома используется `docker compose down -v` (необратимо).

**Быстрая демонстрация без Docker**: установить Python 3.12, запустить `start-demo.bat`. Этот дополнительный режим использует SQLite и не заменяет требуемую PostgreSQL-конфигурацию. Остановка Ctrl+C. Для запуска в Linux/macOS: создать venv, установить requirements.txt, задать DATABASE_URL=sqlite:///./demo.db, выполнить python -m scripts.create_schema и python -m uvicorn app.main:app. 

## Как проверить вручную

В верхней панели смените роль и имя исполнителя. Сотрудник создаёт заявку и отправляет её. Руководитель согласует, если стоимость не выше лимита, иначе может вернуть или отклонить. HR и центр независимо фиксируют результаты, после второго ответа статус checked. Система подтверждает запись или закрывает с отказом. HR завершает обучение. Действия системы, включая expire, запускаются вручную. Граф истории показывает каждое действие. Аутентификации нет — это учебная модель.

## API и архитектура

- /api/v1/training-requests (POST, GET); /{id} (GET); /{id}/actions (GET); /{id}/actions/{action} (POST); /{id}/history (GET)
- /health: SELECT 1, HTTP 200; при недоступной БД 503.
- X-Role: employee / manager / hr / center / system. X-Actor — имя (для кириллицы UTF-8 percent-encoding).
- Пример: POST /api/v1/training-requests с заголовками X-Role: employee и X-Actor: Student, JSON с полями employee, department, course, training_center, cost, budget, start_date, duration_hours, reason. Затем POST /api/v1/training-requests/{id}/actions/submit с телом {}.
- GET списка поддерживает повторяющийся status, department, created_from, created_to, limit, offset.
- app/states.py: отдельный класс на каждое состояние. app/service.py: транзакции и блокировка строки FOR UPDATE в PostgreSQL. app/models.py: таблицы и ограничители. scripts/create_schema.py создаёт схему, добавляет защиту истории от UPDATE/DELETE.
- docs/process.bpmn и process.png, docs/states.dot и states.png, docs/transitions.csv и states.md — модели процесса.
- app/static — веб-интерфейс без отдельной сборки.
- .github/workflows/pipeline.yml — lint, test, build, deploy.

## Проверки

```sh
python -m pip install -r requirements-dev.txt
ruff check .
# Для PostgreSQL: установить DATABASE_URL или POSTGRES_PASSWORD/POSTGRES_HOST.
python -m scripts.create_schema
pytest -q
python -m scripts.smoke # при работающем сервере
```

Без настройки БД pytest выбирает временную SQLite (для быстрой проверки). GitHub Actions использует PostgreSQL 16. 

## GitHub

Пошаговое завершение разделов IX–XI методички — [docs/GITHUB.md](docs/GITHUB.md).
После создания публичного репозитория заменить относительный бейдж вверху на абсолютный URL https://github.com/OWNER/REPO/actions/workflows/pipeline.yml/badge.svg и ссылку на страницу workflow. Это обеспечивает корректное отображение бейджа в README. Не отправлять секреты в Git.
