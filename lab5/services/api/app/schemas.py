from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, StrictInt, model_validator


class OperationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation_id: str
    type: Literal["purchase", "return", "redeem"]
    customer_id: str
    store_id: str
    check_number: str
    occurred_at: datetime
    amount: Decimal | None = None
    points: StrictInt | None = None

    @model_validator(mode="after")
    def validate_operation_fields(self):
        supplied = self.model_fields_set

        if self.type == "purchase":
            if "amount" not in supplied or self.amount is None:
                raise ValueError("Для purchase поле amount обязательно")
            if not self.amount.is_finite() or self.amount <= Decimal("0"):
                raise ValueError("Поле amount должно быть положительным числом")
            if "points" in supplied:
                raise ValueError("Для purchase поле points должно отсутствовать")

        elif self.type == "return":
            if "amount" in supplied or "points" in supplied:
                raise ValueError("Для return поля amount и points должны отсутствовать")

        elif self.type == "redeem":
            if "amount" not in supplied or self.amount is None:
                raise ValueError("Для redeem поле amount обязательно")
            if not self.amount.is_finite() or self.amount <= Decimal("0"):
                raise ValueError("Поле amount должно быть положительным числом")
            if "points" not in supplied or self.points is None:
                raise ValueError("Для redeem поле points обязательно")
            if self.points <= 0:
                raise ValueError("Поле points должно быть положительным целым числом")

        return self
