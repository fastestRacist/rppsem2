from decimal import Decimal
from pathlib import Path
import importlib.util


ROOT = Path(__file__).resolve().parents[1]
DOMAIN_PATH = ROOT / "services" / "worker" / "app" / "domain.py"
spec = importlib.util.spec_from_file_location("worker_domain", DOMAIN_PATH)
domain = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(domain)
PurchaseInfo = domain.PurchaseInfo
calculate_operation = domain.calculate_operation


def op(kind: str, **kwargs):
    base = {
        "operation_id": "op-1",
        "type": kind,
        "customer_id": "C1",
        "store_id": "S1",
        "check_number": "S1-001",
        "occurred_at": "2026-11-10T14:32:05+07:00",
    }
    base.update(kwargs)
    return base


def test_purchase_awards_five_percent_and_discards_fraction():
    result = calculate_operation(
        op("purchase", amount="2490.00"), balance=100
    )
    assert (result.status, result.points_delta, result.balance_after) == (
        "applied", 124, 224
    )
    result_fraction = calculate_operation(
        op("purchase", amount="1999.99"), balance=0
    )
    assert result_fraction.points_delta == 99


def test_duplicate_purchase_is_rejected_without_balance_change():
    result = calculate_operation(
        op("purchase", amount="100.00"),
        balance=80,
        duplicate_purchase=True,
    )
    assert result.status == "rejected"
    assert result.reject_reason == "duplicate_purchase"
    assert result.points_delta == 0
    assert result.balance_after == 80


def test_return_validation_order_and_full_points_reversal():
    missing = calculate_operation(op("return"), balance=50)
    assert missing.reject_reason == "purchase_not_found"

    other_customer = calculate_operation(
        op("return", customer_id="C2"),
        balance=50,
        purchase=PurchaseInfo(customer_id="C1", points_awarded=12),
    )
    assert other_customer.reject_reason == "customer_mismatch"

    already = calculate_operation(
        op("return"),
        balance=50,
        purchase=PurchaseInfo(customer_id="C1", points_awarded=12),
        already_returned=True,
    )
    assert already.reject_reason == "already_returned"

    applied = calculate_operation(
        op("return"),
        balance=4,
        purchase=PurchaseInfo(customer_id="C1", points_awarded=12),
    )
    assert applied.status == "applied"
    assert applied.points_delta == -12
    assert applied.balance_after == -8


def test_return_can_create_negative_balance_and_future_accrual_pays_debt():
    returned = calculate_operation(
        op("return"),
        balance=2,
        purchase=PurchaseInfo(customer_id="C1", points_awarded=10),
    )
    purchase = calculate_operation(
        op("purchase", amount="100.00"), balance=returned.balance_after
    )
    assert returned.balance_after == -8
    assert purchase.points_delta == 5
    assert purchase.balance_after == -3


def test_redeem_checks_thirty_percent_before_balance():
    limit = calculate_operation(
        op("redeem", amount="249.00", points=75), balance=1
    )
    assert limit.reject_reason == "limit_exceeded"

    insufficient = calculate_operation(
        op("redeem", amount="249.00", points=70), balance=10
    )
    assert insufficient.reject_reason == "insufficient_balance"

    accepted = calculate_operation(
        op("redeem", amount="249.00", points=70), balance=100
    )
    assert accepted.status == "applied"
    assert accepted.points_delta == -70
    assert accepted.balance_after == 30


def test_rejected_operation_keeps_balance_and_zero_delta():
    result = calculate_operation(
        op("redeem", amount="10.00", points=4), balance=25
    )
    assert result.reject_reason == "limit_exceeded"
    assert result.points_delta == 0
    assert result.balance_after == 25
