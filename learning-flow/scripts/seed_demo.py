"""Load five illustrative requests through the real API (no direct data modification)."""
import json
import os
from urllib.parse import quote
from urllib.request import Request, urlopen

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000") + "/api/v1/training-requests"
ACTORS = {"employee": "Алексей Морозов", "manager": "Марина Волкова", "hr": "Елена Соколова",
          "center": "Иван Белов", "system": "Система"}


def api(path="", body=None, role="employee"):
    headers = {"X-Role": role, "X-Actor": quote(ACTORS[role]), "Content-Type": "application/json"}
    with urlopen(Request(BASE + path, headers=headers, data=None if body is None else json.dumps(body).encode()),
                 timeout=10) as r:
        return json.load(r)


def main():
    if api("?limit=1")["total"]:
        print("Журнал уже содержит записи. Демо-данные не добавлены.")
        return

    def create(employee, department, course, cost, budget, start, hours, center="Учебный центр «Практика»"):
        return api(body={"employee": employee, "department": department, "course": course,
                         "training_center": center, "cost": str(cost), "budget": str(budget),
                         "start_date": start, "duration_hours": hours,
                         "reason": "Повышение квалификации и применение новых знаний в рабочих проектах."})

    def action(item, code, role, **body):
        return api(f"/{item['id']}/actions/{code}", body, role)

    completed = create("Анна Романова", "Маркетинг", "Аналитика маркетинговых данных", 18500, 25000, "2026-12-10", 24)
    action(completed, "submit", "employee")
    action(completed, "approve", "manager")
    action(completed, "check_eligibility", "hr", hr_result="eligible")
    action(completed, "check_availability", "center", center_result="available")
    action(completed, "schedule", "system")
    action(completed, "complete", "hr", comment="Курс успешно пройден.")
    revision = create("Дмитрий Орлов", "Продажи", "Управление переговорами", 42000, 30000, "2027-01-20", 32)
    action(revision, "submit", "employee")
    action(revision, "request_revision", "manager", comment="Подберите курс в пределах бюджета.")
    scheduled = create("Ольга Петрова", "Финансы", "Автоматизация отчётности", 24800, 30000, "2027-01-18", 24)
    action(scheduled, "submit", "employee")
    action(scheduled, "approve", "manager")
    action(scheduled, "check_availability", "center", center_result="available")
    action(scheduled, "check_eligibility", "hr", hr_result="eligible")
    action(scheduled, "schedule", "system")
    reviewing = create("Илья Сидоров", "ИТ", "Python для автоматизации", 32000, 40000, "2027-02-01", 48)
    action(reviewing, "submit", "employee")
    action(reviewing, "approve", "manager")
    action(reviewing, "check_eligibility", "hr", hr_result="eligible", comment="Программа соответствует профилю.")
    draft = create("Алексей Морозов", "Аналитика", "SQL и визуализация данных", 24000, 35000, "2027-02-08", 36)
    action(draft, "submit", "employee")
    create("Ксения Новикова", "HR", "Оценка компетенций", 16200, 20000, "2027-02-10", 16)
    print("Добавлено 6 демонстрационных заявок.")


if __name__ == "__main__":
    main()
