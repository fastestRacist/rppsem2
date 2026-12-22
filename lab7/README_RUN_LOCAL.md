# Локальный запуск без Docker (разделы II-III)

Этот вариант нужен для демонстрации счётчика в памяти процесса. PostgreSQL должен быть запущен отдельно, так как периодическая задача из раздела V использует базу данных.

1. Установить зависимости:

   ```bash
   python -m venv .venv
   # Linux/macOS:
   source .venv/bin/activate
   # Windows PowerShell:
   # .venv\\Scripts\\Activate.ps1
   pip install -r requirements.txt
   ```

2. Создать таблицы из `db/init.sql` в PostgreSQL.
3. Запустить три экземпляра в разных терминалах, установив `COUNT_STORAGE=memory`:

   ```bash
   # Терминал 1
   INSTANCE_ID=instance-1 PORT=5001 COUNT_STORAGE=memory DB_HOST=localhost python app.py

   # Терминал 2
   INSTANCE_ID=instance-2 PORT=5002 COUNT_STORAGE=memory DB_HOST=localhost python app.py

   # Терминал 3
   INSTANCE_ID=instance-3 PORT=5003 COUNT_STORAGE=memory DB_HOST=localhost python app.py
   ```

   В PowerShell переменные перед запуском задаются через `$env:INSTANCE_ID="instance-1"; $env:PORT="5001"; $env:COUNT_STORAGE="memory"; python app.py`.

4. В четвёртом терминале запустить балансировщик:

   ```bash
   INSTANCES=http://localhost:5001,http://localhost:5002,http://localhost:5003 PORT=8000 python load_balancer.py
   ```

5. Выполнить проверки из `README.md`.

Для режима PostgreSQL установить `COUNT_STORAGE=postgres` для каждого экземпляра и задать параметры подключения к базе.
