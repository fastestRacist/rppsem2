from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

STATUSES = (
    "draft", "manager_review", "revision", "parallel_review", "checked",
    "scheduled", "completed", "rejected", "cancelled", "expired",
)


def now():
    return datetime.now(timezone.utc)


class TrainingRequest(Base):
    __tablename__ = "training_requests"
    __table_args__ = (
        CheckConstraint(f"status IN {STATUSES}", name="ck_request_status"),
        CheckConstraint("cost > 0 AND budget > 0", name="ck_request_money"),
        CheckConstraint("duration_hours > 0", name="ck_request_duration"),
        CheckConstraint("hr_result IS NULL OR hr_result IN ('eligible','ineligible')", name="ck_hr_result"),
        CheckConstraint("center_result IS NULL OR center_result IN ('available','unavailable')", name="ck_center_result"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    number: Mapped[str] = mapped_column(String(28), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now, onupdate=now)
    employee: Mapped[str] = mapped_column(String(130), nullable=False)
    department: Mapped[str] = mapped_column(String(130), nullable=False, index=True)
    course: Mapped[str] = mapped_column(String(180), nullable=False)
    training_center: Mapped[str] = mapped_column(String(180), nullable=False)
    cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    budget: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    duration_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    hr_result: Mapped[str | None] = mapped_column(String(20))
    center_result: Mapped[str | None] = mapped_column(String(20))


class History(Base):
    __tablename__ = "request_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[UUID] = mapped_column(ForeignKey("training_requests.id", ondelete="RESTRICT"), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24))
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(30), nullable=False)
    actor: Mapped[str] = mapped_column(String(130), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now)
