import logging
import os
import threading
import time
from urllib.parse import urlparse

import requests
from flask import Flask, Response, jsonify, request


PORT = int(os.getenv("PORT", "8000"))
HEALTH_CHECK_INTERVAL = 5
HEALTH_CHECK_TIMEOUT = 1
HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [load-balancer] %(message)s",
)
logger = logging.getLogger("load-balancer")

app = Flask(__name__)
_pool_lock = threading.Lock()
_instances = []
_next_instance = 0


def make_instance(host, port):
    host = str(host).strip()
    port = int(port)
    if not host or not 1 <= port <= 65535:
        raise ValueError("Укажите корректные host и port")
    return {
        "host": host,
        "port": port,
        "address": f"http://{host}:{port}",
        "available": False,
    }


def load_initial_instances():
    values = os.getenv(
        "INSTANCES",
        "http://localhost:5001,http://localhost:5002,http://localhost:5003",
    )
    for value in values.split(","):
        value = value.strip()
        if not value:
            continue
        parsed = urlparse(value)
        if not parsed.hostname or not parsed.port:
            raise ValueError(f"Некорректный адрес экземпляра: {value}")
        _instances.append(make_instance(parsed.hostname, parsed.port))


def check_instance(instance):
    healthy = False
    try:
        response = requests.get(
            f"{instance['address']}/health",
            timeout=HEALTH_CHECK_TIMEOUT,
        )
        healthy = response.status_code == 200
    except requests.RequestException:
        healthy = False

    key = (instance["host"], instance["port"])
    with _pool_lock:
        for current in _instances:
            if (current["host"], current["port"]) == key:
                current["available"] = healthy
                break


def check_all_instances():
    with _pool_lock:
        snapshot = [dict(instance) for instance in _instances]
    for instance in snapshot:
        check_instance(instance)


def health_check_worker():
    while True:
        check_all_instances()
        time.sleep(HEALTH_CHECK_INTERVAL)


def start_health_checker():
    check_all_instances()
    thread = threading.Thread(
        target=health_check_worker,
        name="health-checker",
        daemon=True,
    )
    thread.start()
    return thread


def get_next_instance():
    global _next_instance
    with _pool_lock:
        active = [instance for instance in _instances if instance["available"]]
        if not active:
            return None
        instance = active[_next_instance % len(active)]
        _next_instance = (_next_instance + 1) % len(active)
        return dict(instance)


def instance_status(instance):
    return {
        "host": instance["host"],
        "port": instance["port"],
        "status": "доступен" if instance["available"] else "недоступен",
    }


@app.get("/instances")
def list_instances():
    with _pool_lock:
        result = [instance_status(instance) for instance in _instances]
    return jsonify({"instances": result})


@app.post("/instances")
def add_instance():
    data = request.get_json(silent=True) or {}
    host = data.get("host")
    port = data.get("port")
    if host is None or port is None:
        return jsonify({"error": "Требуются параметры host и port"}), 400

    try:
        instance = make_instance(host, port)
    except (TypeError, ValueError):
        return jsonify({"error": "Некорректные параметры host и port"}), 400

    with _pool_lock:
        exists = any(
            item["host"] == instance["host"] and item["port"] == instance["port"]
            for item in _instances
        )
        if exists:
            return jsonify({"error": "Экземпляр уже есть в пуле"}), 409
        _instances.append(instance)

    check_instance(instance)
    return jsonify(instance_status(instance)), 201


@app.delete("/instances/<path:host_port>")
def delete_instance(host_port):
    try:
        host, port_text = host_port.rsplit(":", 1)
        port = int(port_text)
    except (ValueError, TypeError):
        return jsonify({"error": "Ожидается адрес в формате host:port"}), 400

    with _pool_lock:
        for index, instance in enumerate(_instances):
            if instance["host"] == host and instance["port"] == port:
                del _instances[index]
                return jsonify({"message": "Экземпляр удалён из пула"})

    return jsonify({"error": "Экземпляр не найден"}), 404


def forward_request(path):
    instance = get_next_instance()
    if instance is None:
        return jsonify({"error": "Нет доступных экземпляров сервиса"}), 503

    target_url = f"{instance['address']}/{path}"
    if request.query_string:
        target_url += f"?{request.query_string.decode('latin-1')}"

    excluded_headers = {"host", "content-length", "connection"}
    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in excluded_headers
    }

    try:
        backend_response = requests.request(
            method=request.method,
            url=target_url,
            headers=headers,
            data=request.get_data(),
            cookies=request.cookies,
            allow_redirects=False,
            timeout=10,
        )
    except requests.RequestException as error:
        check_instance(instance)
        logger.warning("Ошибка запроса к %s: %s", instance["address"], error)
        return jsonify({"error": "Ошибка связи с экземпляром сервиса"}), 502

    excluded_response_headers = {
        "content-encoding",
        "content-length",
        "transfer-encoding",
        "connection",
    }
    response_headers = {
        key: value
        for key, value in backend_response.headers.items()
        if key.lower() not in excluded_response_headers
    }
    return Response(
        backend_response.content,
        status=backend_response.status_code,
        headers=response_headers,
    )


@app.route("/", defaults={"path": ""}, methods=HTTP_METHODS)
@app.route("/<path:path>", methods=HTTP_METHODS)
def proxy(path):
    return forward_request(path)


if __name__ == "__main__":
    load_initial_instances()
    start_health_checker()
    app.run(host="0.0.0.0", port=PORT, debug=False, use_reloader=False, threaded=True)
