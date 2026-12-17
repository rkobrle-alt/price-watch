"""Cross-channel shopping assistant, price evidence and weekly care."""

import gzip
import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.domain import Currency, Money
from infrastructure.dashboard import care, weekly
from infrastructure.homeassistant import HomeAssistantError
from infrastructure.providers.lidl.provider import _label
from infrastructure.smart_alerts import SmartAlerts
from infrastructure.notifications.homeassistant import HomeAssistantDailyDiscountDigestChannel
from tests.integration.test_smart_alerts import NOW, LIMIT, setup_alerts, baseline, snap

SUN = NOW.replace(day=22, hour=7)


def toggle(app, field, value=True):
    app.edit(dict(id=str(snap(80).product.id.value), field=field, value=value))


def test_real_label_and_windows(tmp_path, monkeypatch):
    store, app, _, check = setup_alerts(tmp_path)
    baseline(store)
    page = '<div class="buybox-one__price"><s data-x>159,90 Kč</s><div class="ods-price__value">95Kč</div>'
    assert _label(page, Decimal(95)) == Decimal("159.90")
    assert _label(page, Decimal(99)) is None
    assert _label(page.replace("159", "59"), Decimal(95)) is None
    assert _label("", Decimal(95)) is None
    item = snap(95)
    store.save(item)
    key = str(item.product.id.value)
    app.capture_label(item.product, Decimal("159.90"))
    result = app.history(key, NOW)["comparison"]
    assert result["caution"] and result["windows"][0]["saving"] == "5.0"
    assert [w["days"] for w in result["windows"]] == [30, 60, 90]
    app.capture_label(item.product, None)
    app.capture_label(replace(item.product, created_at=NOW + timedelta(days=2)), Decimal(150))
    assert app.history(key, NOW)["comparison"]["declared"] is None
    assert app.history(key, NOW - timedelta(days=50))["comparison"] is None
    monkeypatch.setattr(type(tmp_path), "mkdir", Mock(side_effect=OSError()))
    app.capture_label(item.product, Decimal(150))


def test_watches_across_restarts(tmp_path):
    store, app, client, check = setup_alerts(tmp_path)
    baseline(store)
    toggle(app, "favorite")
    check(snap(95, NOW - timedelta(hours=2), availability=False))
    assert app.history(str(snap(95).product.id.value), NOW)["comparison"]["minimum"] == "100"
    item = snap(90)
    check(item)
    check(item)
    assert len(client.calls) == 1
    title = client.calls[0][2]["title"]
    assert "Znovu skladem po 2 h" in title and "Nové historické minimum" in title
    check(snap(90, NOW + timedelta(minutes=5)))
    toggle(app, "record", False)
    check(snap(85, NOW + timedelta(minutes=10)))
    toggle(app, "hidden")
    check(snap(80, NOW + timedelta(minutes=15)))
    assert len(client.calls) == 1


def test_independent_stock_and_low(tmp_path):
    store, app, client, check = setup_alerts(tmp_path)
    baseline(store)
    toggle(app, "stock")
    check(snap(95, NOW - timedelta(minutes=5), availability=False))
    check(snap(95))
    assert "Znovu skladem" in client.calls[0][2]["title"]
    toggle(app, "stock", False)
    toggle(app, "record")
    check(snap(94, NOW + timedelta(minutes=5)))
    assert "minimum" in client.calls[1][2]["title"]
    delayed = snap(90)
    SmartAlerts(app.path, app, HomeAssistantDailyDiscountDigestChannel(client, "notify.test"),
                LIMIT).process((delayed,), NOW + timedelta(hours=2))
    assert len(client.calls) == 2


def test_sunday_with_receipts_and_verified_archive(tmp_path):
    store, app, client, _ = setup_alerts(tmp_path)
    store.save(snap(100, NOW - timedelta(days=110)))
    baseline(store)
    store.save(snap(95, SUN - timedelta(hours=1), availability=False))
    item = snap(80, SUN, name="<Tool>")
    store.save(item)
    toggle(app, "favorite")
    app.weekly_entity = "notify.test"
    app.dashboard_url = "https://ha.example.org:8123/app/local_price_watch"
    app.shopping.view(SUN, dict(revision=0, action="buy", id=str(item.product.id.value),
                                day=SUN.date().isoformat(), qty=1, paid="80"))
    app.scheduled(SUN - timedelta(minutes=1), client)
    assert not client.calls
    app.scheduled(SUN, client)
    app.scheduled(SUN + timedelta(hours=1), client)
    assert len(client.calls) == 1
    domain, action, payload = client.calls[0]
    assert app.dashboard_url in payload["message"] and app.dashboard_url in payload["html"]
    assert (domain, action) == ("smtp", "send_message")
    assert all(t in payload["html"] for t in ("TOP 10", "Koupit", "&lt;Tool&gt;", "úspora 20", "po 1 h", "pokles o 20"))
    folder = tmp_path / "automatic-care"
    with closing(sqlite3.connect(folder / "catalog.sqlite3")) as db:
        assert db.execute("SELECT COUNT(*) FROM observations").fetchone()[0] == 11
    with gzip.open(folder / "history.jsonl.gz") as stream:
        assert len(stream.readlines()) == 1
    assert len(store.history(item.product.id)) == 11
    assert app.diagnostics.stats["care"]["archived"] == 1
    assert care._maintain(app.path, SUN + timedelta(days=8))["status"] == "ok"


def test_report_filters_and_uncertain_handoff(tmp_path):
    store, app, client, _ = setup_alerts(tmp_path)
    baseline(store)
    store.save(snap(90, SUN, availability=False))
    toggle(app, "favorite")
    assert "nedostupné" in weekly._report(app, SUN)[1]
    toggle(app, "hidden")
    assert "nedostupné" not in weekly._report(app, SUN)[1]
    toggle(app, "hidden", False)
    store.save(snap(85, SUN, current_price=Money(Decimal(85), Currency.EUR), original_price=None))
    assert "85 Kč" not in weekly._report(app, SUN)[1]
    store.save(snap(85, SUN))
    assert "85 Kč" in weekly._report(app, SUN)[1]
    store.save(snap(92, SUN + timedelta(days=1)))
    assert "Počkat" in weekly._report(app, SUN + timedelta(days=1))[1]
    app.weekly_entity = "notify.test"
    client.failure = HomeAssistantError("timeout")
    for _ in range(2):
        app.scheduled(SUN, client)
        assert app.diagnostics.stats["weekly"] == "uncertain"
    assert len(client.calls) == 1


def test_flat_week_and_independent_mobile_delivery(tmp_path):
    from infrastructure.smart_alerts import MobilePush
    from tests.unit.homeassistant.test_notification_channel import RecordingClient

    store, app, client, _ = setup_alerts(tmp_path)
    baseline(store)
    store.save(snap(100, SUN))
    summary, html = weekly._report(app, SUN)
    assert html.count("Žádné odpovídající položky") == 5
    assert "bez srovnatelných nákupů" in summary
    toggle(app, "stock")
    toggle(app, "record")
    store.save(snap(100, SUN + timedelta(minutes=5), availability=False))
    current = snap(80, SUN + timedelta(minutes=10))
    store.save(current)
    phone = RecordingClient()
    channel = HomeAssistantDailyDiscountDigestChannel(client, "notify.test", html_enabled=True)
    for _ in range(2):
        mobile = MobilePush(phone, ("notify.mobile_app_phone",), app, lambda: current.timestamp)
        SmartAlerts(app.path, app, channel, LIMIT, mobile).process((current,), current.timestamp)
    assert len(client.calls) == len(phone.calls) == 1
    assert "Znovu skladem" in phone.calls[0][2]["title"]
    assert "historické minimum" in phone.calls[0][2]["title"]
    assert phone.calls[0][2]["data"]["actions"][0]["uri"] == current.product.url
    assert weekly._weekly(app, current.timestamp, client, "notify.test") == "accepted"
    assert len(client.calls) == 2


def test_care_fails_closed(tmp_path, monkeypatch):
    store, app, client, check = setup_alerts(tmp_path)
    check(snap(90))
    app.weekly_entity = "notify.test"
    (tmp_path / "weekly-shopping.json").write_text("{")
    monkeypatch.setattr(care.shutil, "disk_usage", lambda _: SimpleNamespace(free=1))
    app.scheduled(SUN, client)
    assert app.diagnostics.stats["weekly"] == "error"
    assert app.diagnostics.stats["care"]["status"] == "space"
    monkeypatch.setattr(care.shutil, "disk_usage", lambda _: SimpleNamespace(free=10**10))
    db = Mock()
    db.execute.return_value.fetchall.return_value = [("error",)]
    with monkeypatch.context() as m:
        m.setattr(care.sqlite3, "connect", lambda *a, **kw: db)
        app.scheduled(SUN, client)
        assert app.diagnostics.stats["care"]["status"] == "error"
    original = gzip.open
    with monkeypatch.context() as m:
        m.setattr(care.gzip, "open", lambda file, mode, **kw: original(file, mode, **kw) if mode == "wb" else open(__file__, "rb"))
        with pytest.raises(ValueError, match="Archive"):
            care._maintain(app.path, SUN)
    assert not (tmp_path / "automatic-care" / "catalog.sqlite3").exists()
