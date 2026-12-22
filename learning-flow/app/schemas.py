from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Role = Literal["employee", "manager", "hr", "center", "system"]
Status = Literal["draft", "manager_review", "revision", "parallel_review", "checked", "scheduled",
                 "completed", "rejected", "cancelled", "expired"]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=130)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Comment = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Money = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2, allow_inf_nan=False)]
Hours = Annotated[int, Field(ge=1, le=2000)]
HRResult = Literal["eligible", "ineligible"]
CenterResult = Literal["available", "unavailable"]


class RequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee: Short
    department: Short
    course: Long
    training_center: Long
    cost: Money
    budget: Money
    start_date: date
    duration_hours: Hours
    reason: Reason


class RequestOut(RequestCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    number: str
    status: Status
    created_at: datetime
    updated_at: datetime
    hr_result: HRResult | None
    center_result: CenterResult | None


class ActionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: Comment | None = None
    employee: Short | None = None
    department: Short | None = None
    course: Long | None = None
    training_center: Long | None = None
    cost: Money | None = None
    budget: Money | None = None
    start_date: date | None = None
    duration_hours: Hours | None = None
    reason: Reason | None = None
    hr_result: HRResult | None = None
    center_result: CenterResult | None = None

    @model_validator(mode="after")
    def reject_null_changes(self):
        for key in self.model_fields_set - {"comment"}:
            if getattr(self, key) is None:
                raise ValueError(f"{key}: пустое значение недопустимо")
        return self


class ListOut(BaseModel):
    items: list[RequestOut]
    total: int


class ActionOut(BaseModel):
    code: str
    label: str
    role: Role
    fields: list[str]
    description: str


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    request_id: UUID
    action: str
    from_status: Status | None
    to_status: Status
    actor_role: Role
    actor: str
    comment: str | None
    occurred_at: datetime


class ErrorOut(BaseModel):
    error: str
    detail: str


class HealthOut(BaseModel):
    status: Literal["ok"]
    db: Literal["ok"]
