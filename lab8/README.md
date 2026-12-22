# Лабораторная работа № 8

**Тема:** «Реализация конвейера непрерывной поставки».

Проект реализует функцию расчёта стоимости заказа со скидкой, автоматические тесты, проверку стиля кода, аудит зависимостей и конвейер GitHub Actions.

## 1. Структура репозитория

```text
.
├── .github/
│   └── workflows/
│       └── ci.yml
├── app/
│   ├── __init__.py
│   └── discount.py
├── tests/
│   └── test_discount.py
├── pyproject.toml
├── requirements.txt
├── .gitignore
└── README.md
```

GitHub ищет файлы конвейеров в каталоге `.github/workflows`.

## 2. Требования к приложению

Функция `final_price(amount: int) -> int`:

- при `amount <= 0` выбрасывает `ValueError`;
- при `amount >= 5000` применяет скидку 5 %;
- при `amount < 5000` возвращает исходную сумму;
- результат округляется вниз до целого рубля.

Вычисление скидки выполнено целочисленно: `amount * 95 // 100`. Это сразу отбрасывает дробную часть и не использует приближённую арифметику с плавающей точкой.

## 3. Запуск в Windows PowerShell

Откройте PowerShell в папке проекта.

Если виртуальное окружение ещё не создано:

```powershell
python -m venv .venv
```

При запрете запуска сценариев разрешите активацию только для текущего окна PowerShell:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Активируйте окружение:

```powershell
.\.venv\Scripts\Activate.ps1
```

Установите зависимости:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Запустите тесты:

```powershell
pytest
```

Запустите линтер:

```powershell
ruff check .
```

Проверьте зависимости:

```powershell
pip-audit -r requirements.txt
```

## 4. Создание публичного репозитория GitHub

1. Откройте GitHub и выберите **New repository**.
2. Укажите имя репозитория.
3. Выберите **Public**.
4. Создайте репозиторий. Чтобы не создавать дополнительные файлы на GitHub, README и `.gitignore` можно не добавлять через веб-интерфейс: они уже находятся в этом проекте.
5. В PowerShell из корня проекта выполните команды. В URL замените `<имя-пользователя>` и `<имя-репозитория>` своими значениями.

```powershell
git init
git add .
git commit -m "Add discount application and CI"
git branch -M main
git remote add origin https://github.com/<имя-пользователя>/<имя-репозитория>.git
git push -u origin main
```

## 5. Конвейер GitHub Actions

Файл конвейера: `.github/workflows/ci.yml`.

Он запускается:

- при `push` в ветку `main`;
- при `pull_request`, направленном в ветку `main`.

В конвейере три независимых job:

| Job | Команда | Назначение |
|---|---|---|
| `lint` | `ruff check .` | Проверка кода линтером |
| `tests` | `pytest` | Запуск автоматических тестов |
| `audit` | `pip-audit -r requirements.txt` | Проверка зависимостей на известные уязвимости |

Каждый job запускается на отдельной чистой машине, поэтому в каждом job повторяются получение кода, установка Python и установка зависимостей.

После отправки первого коммита откройте вкладку **Actions** репозитория и проверьте выполнение трёх job. Для задания нужно зафиксировать фактический результат и сохранить скриншот успешного запуска.

## 6. Запрет слияния непроверенного кода

Сначала выполните хотя бы один запуск workflow: только после этого проверки `lint`, `tests` и `audit` появятся в списке доступных status checks.

В GitHub откройте:

**Settings → Rules → Rulesets → New ruleset → New branch ruleset**.

Настройте правило:

1. `Ruleset Name` — любое имя; `Enforcement status` — `Active`.
2. `Target branches` → `Add target` → `Include default branch`.
3. Включите `Require a pull request before merging`; `Required approvals` установите в `0`.
4. Включите `Require status checks to pass` и добавьте `lint`, `tests`, `audit`.
5. Нажмите `Create`.

## 7. Демонстрация ошибки lint и исправления

После настройки ruleset создайте ветку от актуальной `main`:

```powershell
git switch main
git pull
git switch -c demo/lint-error
```

В начало `app/discount.py` временно добавьте неиспользуемый импорт:

```python
import os
```

Сохраните файл, отправьте ветку и создайте pull request в `main`:

```powershell
git add app/discount.py
git commit -m "Add unused import for lint check"
git push -u origin demo/lint-error
```

В веб-интерфейсе GitHub откройте pull request из `demo/lint-error` в `main`. Дождитесь завершения проверок. `lint` должен завершиться ошибкой из-за правила `F401`; слияние должно быть заблокировано.

Исправьте ошибку в той же ветке, удалив `import os`, затем выполните:

```powershell
git add app/discount.py
git commit -m "Remove unused import"
git push
```

Дождитесь успешного выполнения `lint`, `tests` и `audit`, после чего выполните слияние pull request.

## 8. Демонстрация ошибки tests

Создайте новую ветку от обновлённой `main`:

```powershell
git switch main
git pull
git switch -c demo/test-error
```

В `app/discount.py` временно измените порог скидки с `5000` на `6000`:

```python
if amount >= 6000:
    return amount * 95 // 100
```

Отправьте ветку:

```powershell
git add app/discount.py
git commit -m "Change discount threshold for tests check"
git push -u origin demo/test-error
```

Создайте pull request в `main`. Тест для суммы `5000` должен завершиться ошибкой, потому что по заданию скидка начинается с `5000`. Проверка `tests` должна быть неуспешной, а слияние — заблокированным. Закройте pull request без слияния.

После демонстрации вернитесь к `main`:

```powershell
git switch main
git pull
```

## 9. Команды из дополнительного материала

### Ruff

```powershell
ruff check .
ruff check app/discount.py
ruff check --fix .
ruff check --select F401 .
ruff check --ignore E501 .
ruff check --statistics .
ruff format .
ruff format --check .
```

Часто встречающиеся правила:

- `F401` — импорт не используется;
- `F841` — переменная не используется;
- `F821` — неопределённое имя;
- `E711` — сравнение с `None` через `==` вместо `is`.

Для отключения проверки одной строки используется комментарий `# noqa: F401` в конце строки.

### Pytest

```powershell
pytest
pytest tests/test_discount.py
pytest -v
pytest -q
pytest -k border
pytest -x
pytest --lf
pytest --tb=short
```

Файлы тестов имеют имя `test_*.py`, функции тестов — `test_*`. Проверки выполняются через `assert`; исключения проверяются через `with pytest.raises(...)`; наборы входных значений удобно проверять с `@pytest.mark.parametrize`.

Коды завершения pytest: `0` — все тесты пройдены; `1` — есть упавшие тесты; `5` — тесты не найдены.

### pip-audit

```powershell
pip-audit
pip-audit -r requirements.txt
pip-audit -r requirements.txt --fix
pip-audit --ignore-vuln PYSEC-2024-38
pip-audit --desc
pip-audit -f json
```

Без известных уязвимостей `pip-audit` выводит `No known vulnerabilities found` и завершается с кодом `0`. При обнаружении уязвимостей выводит таблицу и завершается с кодом `1`.

## 10. Что приложить к отчёту

Фактические результаты нужно получить в собственном GitHub-репозитории. Для отчёта сохраните:

1. страницу публичного репозитория с файлами проекта;
2. вкладку Actions с успешными `lint`, `tests` и `audit`;
3. pull request с ошибкой lint и заблокированным слиянием;
4. тот же pull request после исправления и успешных проверок;
5. pull request с изменённым порогом скидки, упавшим `tests` и заблокированным слиянием;
6. закрытый без слияния pull request с ошибкой tests.

Не подставляйте вымышленные скриншоты или результаты: они должны быть получены после выполнения шагов в вашем репозитории.
