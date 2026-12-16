"""Persisted shopping plans, guarded writes and comparable actual spending."""

from datetime import timedelta
from uuid import uuid4

import pytest

from infrastructure.dashboard import Dashboard
from infrastructure.persistence.sqlite import SqliteStateStore
from infrastructure.providers.lidl import LidlWatchPreferenceSource
from tests.unit.pricing.test_price_history import NOW, observation, prior_days


@pytest.fixture
def shop(tmp_path):
    path = tmp_path / "test.sqlite3"
    store = SqliteStateStore(path)
    for sample in (*reversed(prior_days()), observation("80")):
        store.save(sample)
    key = str(sample.product.id.value)
    def call(action=None, ident=key, **fields):
        # Reconstruct the dashboard on every request to verify durability.
        ledger = Dashboard(path, store, LidlWatchPreferenceSource()).shopping
        if not action:
            return ledger.view(NOW)
        revision = fields.pop("revision", ledger.view(NOW)["revision"])
        return ledger.view(NOW, dict(action=action, id=ident, revision=revision, **fields))
    return key, call


def test_plan_and_overspend_are_atomic_and_reversible(shop):
    key, call = shop
    m = "2026-11"
    assert call()["totals"][m]["remaining"] is None
    call("budget", m, amount="149.99")
    call("list", qty=2)
    result = call("buy", qty=2, day="2026-11-19", paid="150")
    assert result["items"] == {}
    assert result["totals"][m] == dict(spent="150", budget="149.99", remaining="-0.01",
        baseline="200.00", covered=1, savings="50.00", percent="25.0")
    with pytest.raises(FileExistsError):
        call("buy", qty=2, day="2026-11-19", paid="150", revision=2)
    entry = result["entries"][0]
    assert call("undo", entry["key"])["items"][key]["qty"] == 2
    assert not call("remove")["items"]
    assert call("budget", m, amount=None)["totals"][m]["budget"] is None


def test_missing_history_is_excluded_and_overpayment_is_signed(shop):
    key, call = shop
    call("buy", qty=1, day="2026-11-19", paid="115")
    call("buy", qty=1, day="2026-11-17", paid="20")
    result = call("buy", qty=1, day="2026-10-31", paid="10")
    assert result["totals"]["2026-10"]["savings"] is None
    assert result["totals"]["2026-11"]["savings"] == "-15.00"
    assert result["totals"]["2026-11"]["spent"] == "135"
    assert result["totals"]["2026-11"]["covered"] == 1
    assert not call("undo", result["entries"][0]["key"])["items"]


@pytest.mark.parametrize("action,fields", [
    ("budget", {"amount":"25"}), ("budget", {"ident":"2026-10","amount":"0.001"}),
    ("buy", {"qty":1,"day":"2026-11-20","paid":"0"}),
    ("buy", {"qty":1,"day":"2026-11-19","paid":"-10"}),
    ("list", {"qty":True}), ("list", {"qty":0}), ("list", {"qty":1000}),
    ("list", {"qty":1, "ident":str(uuid4())}), ("list", {"ident":2}),
    ("list", {"revision":True}), ("undo", {}), ("unknown", {}),
])
def test_bad_commands_never_commit(shop, action, fields):
    _, call = shop
    with pytest.raises(ValueError):
        call(action, **fields)
    assert call()["revision"] == 0
