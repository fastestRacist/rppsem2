import json
import os
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000")


def request(path, body=None, role="employee"):
    headers = {"X-Role": role, "X-Actor": "Smoke test", "Content-Type": "application/json"}
    data = None if body is None else json.dumps(body).encode()
    with urlopen(Request(BASE + path, data=data, headers=headers), timeout=5) as response:
        return response.status, json.load(response)


def main():
    for _ in range(60):
        try:
            status, health = request("/health")
            if status == 200 and health == {"status": "ok", "db": "ok"}:
                break
        except (URLError, TimeoutError):
            pass
        time.sleep(2)
    else:
        raise RuntimeError("Health check failed")
    status, created = request("/api/v1/training-requests", {
        "employee": "CI Test", "department": "QA", "course": "Python",
        "training_center": "Academy", "cost": "10000", "budget": "20000",
        "start_date": "2027-01-25", "duration_hours": 16, "reason": "Smoke test",
    })
    assert status == 201 and created["status"] == "draft"
    status, updated = request(f"/api/v1/training-requests/{created['id']}/actions/submit", {})
    assert status == 200 and updated["status"] == "manager_review"
    print("Smoke OK: health 200, create 201, submit 200, manager_review")


if __name__ == "__main__":
    main()
