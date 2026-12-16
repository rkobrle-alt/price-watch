"""Persisted history drives the same explanation on both surfaces."""

from datetime import timedelta

from core.notifications import DailyDiscountDigest
from core.pricing import PriceHistoryEngine
from infrastructure.dashboard import Dashboard
from infrastructure.notifications.homeassistant.html_digest import _render_html
from infrastructure.persistence.sqlite import SqliteStateStore
from infrastructure.providers.lidl import LidlWatchPreferenceSource
from tests.unit.pricing.test_price_history import NOW, PRAGUE, observation, prior_days


def test_catalog_and_html_parity_and_expiration(tmp_path):
    path = tmp_path / "offers.sqlite3"
    store = SqliteStateStore(path)
    dashboard = Dashboard(path, store, LidlWatchPreferenceSource())
    current = observation("85")
    for item in (*reversed(prior_days()), current):
        store.save(item)
    row = dashboard.catalog(NOW)["items"][0]
    assert row["score"] == 90
    outlook = dashboard.history(row["id"], NOW)["outlook"]
    assert outlook["low"] is None and outlook["months"][-1][2] == 8
    assert dashboard.catalog(NOW)["items"][0] == row
    a = PriceHistoryEngine(PRAGUE).assess(current, prior_days(), NOW)
    d = DailyDiscountDigest(NOW.date(), NOW, (current.product,), "Text", price_assessments=(a,))
    for title in ["", "Mimořádná sleva"]:
        html = _render_html(d, title)
        assert "90/100 · Koupit nyní" in html and row["reason"] in html
    assert dashboard.catalog(NOW + timedelta(minutes=61))["items"][0]["score"] is None
