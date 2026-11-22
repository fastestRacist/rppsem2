from datetime import datetime, timezone
from pathlib import Path
import importlib.util

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "services" / "api" / "app" / "schemas.py"
spec = importlib.util.spec_from_file_location("api_schemas", SCHEMA_PATH)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)
OperationIn = module.OperationIn

BASE = {
    "operation_id": "OP-1",
    "type": "purchase",
    "customer_id": "C1",
    "store_id": "S1",
    "check_number": "S1-001",
    "occurred_at": "2026-11-10T14:32:05+07:00",
}


def test_purchase_schema_accepts_positive_amount():
    parsed = OperationIn.model_validate({**BASE, "amount": "2490.00"})
    assert str(parsed.amount) == "2490.00"


def test_return_requires_absence_of_amount_and_points():
    data = {**BASE, "type": "return"}
    parsed = OperationIn.model_validate(data)
    assert parsed.amount is None and parsed.points is None
    # При публикации с exclude_unset=True необязательные поля не появятся в JSON.
    assert "amount" not in parsed.model_dump(mode="json", exclude_unset=True)
    assert "points" not in parsed.model_dump(mode="json", exclude_unset=True)


def test_redeem_requires_positive_integer_points_and_amount():
    parsed = OperationIn.model_validate(
        {**BASE, "type": "redeem", "amount": "249.00", "points": 70}
    )
    assert parsed.points == 70


def test_schema_rejects_invalid_field_combinations():
    from pydantic import ValidationError

    invalid_payloads = [
        {**BASE},
        {**BASE, "amount": "0"},
        {**BASE, "amount": "100", "points": 5},
        {**BASE, "type": "return", "amount": "100"},
        {**BASE, "type": "redeem", "amount": "100", "points": 0},
        {**BASE, "type": "redeem", "amount": "100", "points": 1.5},
    ]
    for payload in invalid_payloads:
        try:
            OperationIn.model_validate(payload)
        except ValidationError:
            continue
        raise AssertionError(f"Payload unexpectedly accepted: {payload}")
