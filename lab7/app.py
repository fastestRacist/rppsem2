import logging
import os
import threading
import time

import psycopg2
from flask import Flask, jsonify


INSTANCE_ID = os.getenv("INSTANCE_ID", "instance-1")
PORT = int(os.getenv("PORT", "5001"))
COUNT_STORAGE = os.getenv("COUNT_STORAGE", "memory").lower()
JOB_LOCK_KEY = int(os.getenv("JOB_LOCK_KEY", "7001"))
JOB_INTERVAL = 10

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "lab7"),
    "user": os.getenv("DB_USER", "lab7"),
    "password": os.getenv("DB_PASSWORD", "lab7"),
    "connect_timeout": 3,
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(INSTANCE_ID)

app = Flask(__name__)

_visits = 0
_visits_lock = threading.Lock()


def get_db_connection():
    """Открывает отдельное соединение с PostgreSQL."""
    return psycopg2.connect(**DB_CONFIG)


def get_visits_value():
    if COUNT_STORAGE == "memory":
        with _visits_lock:
            return _visits

    if COUNT_STORAGE == "postgres":
        connection = get_db_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT value FROM counters WHERE name = %s",
                    ("visits",),
                )
                row = cursor.fetchone()
                if row is None:
                    raise RuntimeError("В таблице counters отсутствует строка visits")
                return row[0]
        finally:
            connection.close()

    raise ValueError("COUNT_STORAGE должен быть memory или postgres")


def increment_visits():
    global _visits

    if COUNT_STORAGE == "memory":
        with _visits_lock:
            _visits += 1
            return _visits

    if COUNT_STORAGE == "postgres":
        connection = get_db_connection()
        try:
            with connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "UPDATE counters "
                        "SET value = value + 1 "
                        "WHERE name = 'visits' "
                        "RETURNING value"
                    )
                    row = cursor.fetchone()
                    if row is None:
                        raise RuntimeError("В таблице counters отсутствует строка visits")
                    return row[0]
        finally:
            connection.close()

    raise ValueError("COUNT_STORAGE должен быть memory или postgres")


@app.get("/health")
def health():
    return jsonify({"status": "ok", "instance_id": INSTANCE_ID})


@app.get("/process")
def process_request():
    return jsonify({"instance_id": INSTANCE_ID})


@app.post("/visits")
def post_visits():
    value = increment_visits()
    return jsonify({"instance_id": INSTANCE_ID, "visits": value})


@app.get("/visits")
def get_visits():
    value = get_visits_value()
    return jsonify({"instance_id": INSTANCE_ID, "visits": value})


def run_periodic_job(slot=None):
    """Пытается выполнить задачу один раз за 10-секундный интервал."""
    if slot is None:
        slot = int(time.time()) // JOB_INTERVAL * JOB_INTERVAL

    connection = get_db_connection()
    try:
        with connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_try_advisory_xact_lock(%s)",
                    (JOB_LOCK_KEY,),
                )
                lock_acquired = cursor.fetchone()[0]

                if not lock_acquired:
                    logger.info("Задача пропущена: advisory lock занят, slot=%s", slot)
                    return False

                cursor.execute(
                    "SELECT 1 FROM job_runs WHERE slot = %s",
                    (slot,),
                )
                if cursor.fetchone() is not None:
                    logger.info("Задача уже выполнялась в этом интервале, slot=%s", slot)
                    return False

                # Факт выполнения задачи фиксируется в той же транзакции, что и блокировка.
                cursor.execute(
                    "INSERT INTO job_runs (slot, instance_id, started_at) "
                    "VALUES (%s, %s, NOW())",
                    (slot, INSTANCE_ID),
                )
                logger.info("Периодическая задача выполнена, slot=%s", slot)
                return True
    finally:
        connection.close()


def periodic_job_worker():
    """Запускает задачу на границах 10-секундных интервалов."""
    while True:
        now = time.time()
        slot = int(now) // JOB_INTERVAL * JOB_INTERVAL
        try:
            run_periodic_job(slot)
        except Exception:
            logger.exception("Ошибка выполнения периодической задачи")

        next_run = (int(now) // JOB_INTERVAL + 1) * JOB_INTERVAL
        time.sleep(max(0, next_run - time.time()))


def start_periodic_job():
    thread = threading.Thread(
        target=periodic_job_worker,
        name=f"job-worker-{INSTANCE_ID}",
        daemon=True,
    )
    thread.start()
    return thread


if __name__ == "__main__":
    start_periodic_job()
    app.run(host="0.0.0.0", port=PORT, debug=False, use_reloader=False, threaded=True)
