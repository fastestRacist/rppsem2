from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError

from app.db import engine, get_db
from app.main import app

BASE = "/api/v1/training-requests"


def headers(role="employee"):
    return {"X-Role": role, "X-Actor": f"Test {role}"}


def create(client, data):
    r = client.post(BASE, json=data, headers=headers())
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "draft"
    return r.json()


def act(client, item, action, role, payload=None):
    return client.post(f"{BASE}/{item['id']}/actions/{action}", json=payload or {}, headers=headers(role))


def approve(client, item):
    assert act(client, item, "submit", "employee").status_code == 200
    r = act(client, item, "approve", "manager")
    assert r.status_code == 200, r.text
    return r.json()


def test_create_and_history(client, data):
    item = create(client, data)
    assert item["number"].startswith("TR-")
    entries = client.get(f"{BASE}/{item['id']}/history").json()
    assert len(entries) == 1
    assert entries[0]["from_status"] is None
    assert entries[0]["to_status"] == "draft"
    assert entries[0]["action"] == "create"


def test_execute_and_wrong_role(client, data):
    item = create(client, data)
    r = act(client, item, "submit", "manager")
    assert r.status_code == 403
    assert r.json()["error"] == "forbidden"
    assert act(client, item, "submit", "employee").json()["status"] == "manager_review"


def test_invalid_action_no_history(client, data):
    item = create(client, data)
    r = act(client, item, "complete", "hr")
    assert r.status_code == 409
    assert set(r.json()) == {"error", "detail"}
    assert len(client.get(f"{BASE}/{item['id']}/history").json()) == 1


def test_condition_and_revision(client, data):
    data["cost"] = "42000"
    item = create(client, data)
    assert act(client, item, "submit", "employee").status_code == 200
    assert act(client, item, "approve", "manager").status_code == 422
    assert act(client, item, "request_revision", "manager").json()["status"] == "revision"
    assert act(client, item, "resubmit", "employee", {"cost": "28000"}).json()["status"] == "manager_review"
    assert act(client, item, "approve", "manager").json()["status"] == "parallel_review"


def test_parallel_success(client, data):
    item = approve(client, create(client, data))
    r = act(client, item, "check_availability", "center", {"center_result": "available"})
    assert r.json()["status"] == "parallel_review"
    assert act(client, item, "check_availability", "center", {"center_result": "available"}).status_code == 409
    r = act(client, item, "check_eligibility", "hr", {"hr_result": "eligible"})
    assert r.json()["status"] == "checked"
    assert act(client, item, "reject_checks", "system").status_code == 422
    assert act(client, item, "schedule", "system").json()["status"] == "scheduled"
    assert act(client, item, "complete", "hr").json()["status"] == "completed"
    assert act(client, item, "complete", "hr").status_code == 409


def test_parallel_refusal_other_order(client, data):
    item = approve(client, create(client, data))
    assert act(client, item, "check_eligibility", "hr", {"hr_result": "ineligible"}).json()["status"] == "parallel_review"
    assert act(client, item, "check_availability", "center", {"center_result": "available"}).json()["status"] == "checked"
    assert act(client, item, "schedule", "system").status_code == 422
    assert act(client, item, "reject_checks", "system").json()["status"] == "rejected"


def test_timer_and_cancel(client, data):
    item = create(client, data)
    assert act(client, item, "submit", "employee").status_code == 200
    assert act(client, item, "expire", "system").json()["status"] == "expired"
    item = create(client, data)
    assert act(client, item, "cancel", "employee").json()["status"] == "cancelled"
    item = create(client, data)
    act(client, item, "submit", "employee")
    act(client, item, "request_revision", "manager")
    assert act(client, item, "cancel", "employee").json()["status"] == "cancelled"


def test_filters_actions_and_validation(client, data):
    item = create(client, data)
    r = client.get(BASE, params=[("status", "draft"), ("status", "revision"), ("department", data["department"]), ("limit", 1)])
    assert r.status_code == 200
    assert r.json()["total"] >= 1
    assert len(r.json()["items"]) == 1
    r = client.get(f"{BASE}/{item['id']}/actions", headers=headers())
    assert {row["code"] for row in r.json()} == {"submit", "cancel"}
    assert client.get(BASE, params={"limit": 101}).status_code == 422
    assert client.get(f"{BASE}/{uuid4()}").status_code == 404
    assert client.post(BASE, json={}, headers=headers()).status_code == 422


def test_history_is_append_only(client, data):
    item = create(client, data)
    h = client.get(f"{BASE}/{item['id']}/history").json()[0]
    try:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM request_history WHERE id = :id"), {"id": h["id"]})
    except DBAPIError:
        pass
    else:
        raise AssertionError("DELETE should be blocked by database trigger")
    assert len(client.get(f"{BASE}/{item['id']}/history").json()) == 1


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "db": "ok"}


def test_health_unavailable(client):
    class Failing:
        def execute(self, _):
            raise OperationalError("SELECT 1", {}, RuntimeError("DB down"))

    app.dependency_overrides[get_db] = lambda: Failing()
    try:
        r = client.get("/health")
        assert r.status_code == 503
        assert r.json()["error"] == "database_unavailable"
    finally:
        app.dependency_overrides.clear()
