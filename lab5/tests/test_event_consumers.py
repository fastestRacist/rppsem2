from pathlib import Path
import importlib.util

ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, relative_path: str):
    path = ROOT / relative_path
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


notifier = load_module(
    "notifier_core", "services/notifier/app/core.py"
)
analytics = load_module(
    "analytics_stats", "services/analytics/app/stats.py"
)


def test_notifier_formats_applied_purchase_and_deduction():
    purchase = {
        "status": "applied", "type": "purchase", "points_delta": 124,
        "balance_after": 1530,
    }
    redeem = {
        "status": "applied", "type": "redeem", "points_delta": -40,
        "balance_after": 1490,
    }
    rejected = {
        "status": "rejected", "type": "return", "points_delta": 0,
        "balance_after": 1490, "reject_reason": "purchase_not_found",
    }
    assert notifier.format_notification(purchase) == "Начислено 124 баллов, баланс 1530"
    assert notifier.format_notification(redeem) == "Списано 40 баллов, баланс 1490"
    assert notifier.format_notification(rejected) == "Операция отклонена: purchase_not_found"


def test_analytics_aggregates_nonnegative_amounts_and_rejections():
    store = analytics.AnalyticsStore()
    events = [
        {"store_id": "S1", "status": "applied", "type": "purchase", "points_delta": 124},
        {"store_id": "S1", "status": "applied", "type": "return", "points_delta": -124},
        {"store_id": "S1", "status": "applied", "type": "redeem", "points_delta": -30},
        {"store_id": "S1", "status": "rejected", "type": "purchase", "points_delta": 0},
        {"store_id": "S2", "status": "rejected", "type": "return", "points_delta": 0},
    ]
    for event in events:
        store.record_event(event)

    s1 = store.get_store("S1")
    assert s1 == {
        "store_id": "S1",
        "accepted_purchase": 1,
        "accepted_return": 1,
        "accepted_redeem": 1,
        "rejected_operations": 1,
        "points_awarded": 124,
        "points_returned": 124,
        "points_redeemed": 30,
    }
    assert store.get_store("S2")["rejected_operations"] == 1
    assert store.get_store("S2")["points_awarded"] == 0
    assert store.stats() == {"events_received": 5}
    assert [x["store_id"] for x in store.all_stores()] == ["S1", "S2"]
