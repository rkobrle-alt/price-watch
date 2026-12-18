"""Production ledger, scheduler and isolated PDF subprocess contracts."""
import subprocess
from datetime import datetime, UTC, timedelta
from unittest.mock import Mock

import pytest

from infrastructure.dashboard import receipts
from infrastructure.dashboard.household import _household, _spec, _report
from infrastructure.homeassistant import HomeAssistantError
from tests.integration.test_smart_alerts import setup_alerts, snap


def test_pdf(monkeypatch):
    pdf = b"%PDF-1.6"
    run = Mock(return_value=Mock(stdout=b"Lidl"))
    monkeypatch.setattr(subprocess, "run", run)
    with receipts._LOCK, pytest.raises(OSError):
        receipts._scan(pdf)
    assert receipts._scan(pdf)["text"] == "Lidl"
    run.return_value.stdout = b" "
    with pytest.raises(ValueError):
        receipts._scan(pdf)
    run.side_effect = subprocess.TimeoutExpired("pdf", 10)
    with pytest.raises(OSError):
        receipts._scan(pdf)


def test_platforms():
    ledger = dict(entries=[dict(day="2027-01-01", paid="7", category="Skryto")],
                  totals={"2026-12":dict(spent="90", savings="-5")})
    _, summary, html = _report(ledger, datetime(2026, 12, 31).date())
    assert "Skryto" not in html and "-5 Kč" in summary and "#bd472c" in html
    assert _spec("Nabíječka PLGK 12 A1") == ("12", "charger", True)
    assert _spec("Aku pila bez akumulátoru X20V Team")[1] == "tool"
    assert _spec("Aku pila 20 V")[0] == "?"
    assert _spec("X12V Team X20V Team")[0] == "?"


def test_household(tmp_path):
    store, app, client, _ = setup_alerts(tmp_path)
    now = datetime(2027, 1, 1, 7, tzinfo=UTC)
    app.weekly_entity = "notify.test"
    view = app.shopping.view
    battery = snap(70, now, name="Akumulátor PAP 20 B1")
    store.save(battery)
    key = str(battery.product.id.value)
    cmd = dict(action="receipt", revision=0, id="scan", shop="<Lidl>", day="2026-12-31", total="80",
               rows=[dict(id=key, paid="70", qty=1, name="Akumulátor", original="PAP"),
                     dict(id="", paid="10", qty=1, name="Jablka", weight="0.420")])
    for weight in ("-1", "0", True):
        with pytest.raises(ValueError):
            view(now, dict(cmd, rows=[cmd["rows"][0], dict(cmd["rows"][1], weight=weight)]))
    state = view(now, cmd)
    assert state["value"] == "70" and state["entries"][1]["weight"] == "0.420"
    assert state["entries"][0]["original"] == "PAP"
    asset = dict(action="asset", id=state["entries"][0]["key"], revision=1, asset=True,
                 until="2027-01-31", family="20", kind="battery", shop="<Lidl>", category="Aku")
    for bad in (dict(id="bad"), dict(asset=1), dict(until=None), dict(until="2025-01-01"),
                dict(kind="?"), dict(family="18")):
        with pytest.raises(ValueError):
            view(now, dict(asset, **bad))
    state = view(now, asset)
    assert state["entries"][0]["due"]
    state = view(now, dict(action="own", id=key, revision=2, family="20", kind="battery", qty=1))
    assert len(state["equipment"]) == 1
    _household(app, now-timedelta(minutes=1), client)
    assert len(client.calls) == 1
    assert client.calls[0][:2] == ("persistent_notification", "create")
    _household(app, now, client)
    _household(app, now, client)
    assert len(client.calls) == 2
    html = client.calls[-1][-1]["html"]
    assert "2026-12" in html and "&lt;Lidl&gt;" in html and "80 Kč" in html
    assert len(client.states) == 6
    assert client.states["sensor.price_watch_accessory_deals"] == "1"
    assert client.states["sensor.price_watch_budget_remaining"] == "unknown"
    assert client.states["sensor.price_watch_inventory_value"] == "70"
    assert client.states["sensor.price_watch_monthly_spend"] == "0"
    view(now, dict(asset, revision=3, asset=False, until=""))
    _household(app, now, client)
    assert client.calls[-1][1] == "dismiss"
    assert client.states["sensor.price_watch_inventory_value"] == "0"
    _household(app, now + timedelta(days=2), client)
    assert client.states["sensor.price_watch_accessory_deals"] == "0"


def test_month_failure(tmp_path):
    _, app, client, _ = setup_alerts(tmp_path)
    app.weekly_entity = "notify.test"
    now = datetime(2027, 1, 1, 8, tzinfo=UTC)
    client.failure = HomeAssistantError("timeout")
    client.set_state = Mock(side_effect=client.failure)
    for _ in range(2):
        _household(app, now, client)
        assert app.diagnostics.stats["monthly"] == "uncertain"
        assert app.diagnostics.stats["household"] == "error"
    assert len(client.calls) == 1
    app.shopping.file.write_text("bad")
    _household(app, now, client)
    assert app.diagnostics.stats["monthly"] == "error"
