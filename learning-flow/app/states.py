from dataclasses import dataclass

from app.errors import DomainError
from app.models import TrainingRequest
from app.schemas import ActionInput

EDIT_FIELDS = (
    "employee", "department", "course", "training_center", "cost", "budget",
    "start_date", "duration_hours", "reason",
)


@dataclass(frozen=True)
class Rule:
    role: str
    label: str
    target: str
    description: str
    fields: tuple[str, ...] = ()


class State:
    rules: dict[str, Rule] = {}

    def available(self, role):
        return [
            {"code": code, "label": rule.label, "role": role, "fields": list(rule.fields),
             "description": rule.description}
            for code, rule in self.rules.items() if rule.role == role
        ]

    def apply(self, item: TrainingRequest, action: str, role: str, payload: ActionInput):
        rule = self.rules.get(action)
        if rule is None:
            raise DomainError(409, "invalid_action", "Действие недоступно в текущем состоянии")
        if rule.role != role:
            raise DomainError(403, "forbidden", "У выбранной роли нет права на действие")
        changes = payload.model_dump(exclude_unset=True, exclude={"comment"})
        unexpected = set(changes) - set(rule.fields)
        if unexpected:
            raise DomainError(422, "invalid_fields", "Недопустимые поля: " + ", ".join(sorted(unexpected)))
        self.check(item, action, changes)
        for field, value in changes.items():
            setattr(item, field, value)
        item.status = self.next_status(item, action, rule)

    def check(self, item, action, changes):
        pass

    def next_status(self, item, action, rule):
        return rule.target


class Draft(State):
    rules = {
        "submit": Rule("employee", "Отправить на согласование", "manager_review", "Передать заявку руководителю"),
        "cancel": Rule("employee", "Отменить заявку", "cancelled", "Закрыть заявку по инициативе сотрудника"),
    }


class ManagerReview(State):
    rules = {
        "approve": Rule("manager", "Согласовать", "parallel_review", "Стоимость не превышает бюджет"),
        "request_revision": Rule("manager", "Вернуть на доработку", "revision", "Сотрудник уточняет данные"),
        "reject": Rule("manager", "Отклонить", "rejected", "Отказать в согласовании"),
        "expire": Rule("system", "Закрыть по сроку", "expired", "Истёк срок согласования (3 дня; имитация таймера)"),
    }

    def check(self, item, action, changes):
        if action == "approve" and item.cost > item.budget:
            raise DomainError(422, "condition_failed", "Стоимость обучения превышает установленный бюджет")


class Revision(State):
    rules = {
        "resubmit": Rule("employee", "Повторно отправить", "manager_review", "Исправить данные и повторно отправить", EDIT_FIELDS),
        "cancel": Rule("employee", "Отменить заявку", "cancelled", "Закрыть заявку по инициативе сотрудника"),
    }


class ParallelReview(State):
    rules = {
        "check_eligibility": Rule("hr", "Проверить соответствие", "parallel_review",
                                  "Проверить соответствие программы профилю сотрудника", ("hr_result",)),
        "check_availability": Rule("center", "Ответить о наличии мест", "parallel_review",
                                   "Учебный центр сообщает о возможности записи", ("center_result",)),
    }

    def check(self, item, action, changes):
        field = self.rules[action].fields[0]
        if getattr(item, field) is not None:
            raise DomainError(409, "already_checked", "Результат этой проверки уже зафиксирован")
        if field not in changes:
            raise DomainError(422, "missing_result", "Необходимо указать результат проверки")

    def next_status(self, item, action, rule):
        return "checked" if item.hr_result is not None and item.center_result is not None else "parallel_review"


class Checked(State):
    rules = {
        "schedule": Rule("system", "Подтвердить запись", "scheduled", "Обе проверки положительные"),
        "reject_checks": Rule("system", "Закрыть с отказом", "rejected", "Хотя бы одна проверка отрицательная"),
    }

    def check(self, item, action, changes):
        positive = item.hr_result == "eligible" and item.center_result == "available"
        if (action == "schedule") != positive:
            raise DomainError(422, "condition_failed", "Результаты проверок не соответствуют выбранному действию")


class Scheduled(State):
    rules = {
        "complete": Rule("hr", "Завершить обучение", "completed", "Зафиксировать прохождение курса"),
    }


class Completed(State):
    pass


class Rejected(State):
    pass


class Cancelled(State):
    pass


class Expired(State):
    pass


STATES = {
    "draft": Draft(), "manager_review": ManagerReview(), "revision": Revision(),
    "parallel_review": ParallelReview(), "checked": Checked(), "scheduled": Scheduled(),
    "completed": Completed(), "rejected": Rejected(), "cancelled": Cancelled(), "expired": Expired(),
}


def get_state(status):
    return STATES[status]
