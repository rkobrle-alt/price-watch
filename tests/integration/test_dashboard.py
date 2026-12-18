"""Exercise the actual ingress handler, SQLite catalog and live digest selection."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from uuid import uuid4

import pytest

from core.state import StateSnapshot, StateStoreError
from core.notifications import DailyDiscountDigestEngine
from core.domain import Percentage
from decimal import Decimal
from core.watch import DigestWatchPolicy
from infrastructure.dashboard import Dashboard, serve_dashboard
from infrastructure.dashboard.server import _Ingress
from infrastructure.persistence.sqlite import SqliteStateStore
from infrastructure.providers.lidl import LidlParksideProvider, LidlWatchPreferenceSource
from tests.unit.notifications.test_personal_watch import product
from tests.unit.providers.test_watch_preferences import URL


@pytest.fixture
def catalog(tmp_path):
    path = tmp_path / "catalog.sqlite3"
    store = SqliteStateStore(path)
    now = datetime.now(UTC)
    for age, price, available in [(26, "200", True), (20, "120", True), (3, "110", False), (0, "80", True)]:
        item = replace(product(price=price, available=available), provider_id=LidlParksideProvider.id, url=URL)
        store.save(StateSnapshot(item, now - timedelta(hours=age)))
    return Dashboard(path, store, LidlWatchPreferenceSource((URL,))), now, str(item.id.value)


def test_live_choices_merge_with_configuration_and_persist(catalog):
    app, now, key = catalog
    first = app.catalog(now)["items"][0]
    assert first["favorite"] and first["drop"] == "40"
    for field, value in [("favorite", False), ("target", "80.00"), ("hidden", True)]:
        app.edit(dict(id=key, field=field, value=value))
    restarted = Dashboard(app.path, app.reader, app.base)
    row = restarted.catalog(now)["items"][0]
    assert row["hidden"] and not row["favorite"] and row["status"] == "reached"
    snapshots = app.reader.latest_snapshots()
    assert DigestWatchPolicy(app.resolve(snapshots)).preference(snapshots[0].product).hidden
    def digest():
        return DailyDiscountDigestEngine().generate(snapshots, Percentage(Decimal(50)), now.date(), now,
                                                    watch_preferences=restarted.resolve(snapshots))
    assert digest().products == ()
    app.edit(dict(id=key, field="hidden", value=False))
    assert "DOSAŽENÉ CÍLOVÉ CENY" in digest().message
    app.edit(dict(id=key, field="target", value=None))
    app.edit(dict(id=key, field="hidden", value=False))
    assert not app.resolve(snapshots).active
    app.edit(dict(id=key, field="reset", value=True))
    assert app.catalog(now)["items"] == [first]
    assert app.history(key, now)["points"][-1][1] == "80"
    assert app.catalog(now - timedelta(minutes=1))["items"][0]["drop"] == "0"


def test_empty_history_and_validation(catalog):
    app, now, key = catalog
    other = product(2, available=False)
    app.reader.save(StateSnapshot(other, now))
    assert app.history(str(other.id.value), now)["points"] == []
    assert len(app.catalog(now)["items"]) == 2
    for data in [None, {}, dict(id=str(uuid4()), field="hidden", value=True),
                 dict(id=key, field="hidden", value=1), dict(id=key, field="unknown", value=True),
                 dict(id=key, field="target", value="-1"), dict(id=key, field="target", value=5)]:
        with pytest.raises(ValueError):
            app.edit(data)
    with pytest.raises(ValueError):
        app.history(str(uuid4()), now)
    assert not app.file.exists()


def test_empty_catalog_and_first_observation(tmp_path):
    path = tmp_path / "empty.sqlite3"
    store = SqliteStateStore(path)
    dashboard = Dashboard(path, store, LidlWatchPreferenceSource())
    now = datetime.now(UTC)
    assert dashboard.catalog(now)["items"] == []
    store.save(StateSnapshot(product(), now))
    assert dashboard.catalog(now)["items"][0]["drop"] == "0"


def test_ingress_routes_and_restricted_edits(catalog, monkeypatch):
    app, now, key = catalog
    assert _Ingress.verify_request(None, None, ("172.30.32.2", 123))
    assert not _Ingress.verify_request(None, None, ("127.0.0.1", 123))
    monkeypatch.setattr(_Ingress, "verify_request", lambda *args: True)
    with serve_dashboard(app, ("127.0.0.1", 0)) as server:
        def call(path, body=None, headers=None):
            client = HTTPConnection(*server.server_address, timeout=5)
            client.request("GET" if body is None else "POST", path, body=body, headers=headers or {})
            response = client.getresponse()
            result = response.status, response.read()
            client.close()
            return result
        for path in ("/", "/style.css", "/app.js", "/advisor.js", "/catalog", "/history/" + key):
            assert call(path)[0] == 200
        assert call("/../options.json")[0] == 404
        assert call("/edit", "{}")[0] == 403
        headers = {"Content-Type": "application/json", "X-Price-Watch": "1"}
        assert call("/receipt.js")[0] == 200
        scan = {**headers, "Content-Type":"application/octet-stream"}
        assert call("/scan", "abc", headers)[0] == 403
        assert call("/scan", b"x", scan)[0] == 400
        assert call("/mail", b"A 19,90", scan)[0] == 200
        assert call("/mail", b"A 19,90", {})[0] == 403
        monkeypatch.setattr("infrastructure.dashboard.server._scan", lambda data: {"text": "CELKEM"})
        assert json.loads(call("/scan", b"sample", scan)[1]) == {"text": "CELKEM"}
        assert call("/shopping")[0] == 200
        assert json.loads(call("/diagnostics")[1]) == {"history":[]}
        cmd = json.dumps(dict(action="list", id=key, revision=0, qty=1))
        assert call("/shopping", cmd)[0] == 403
        assert call("/shopping", "null", headers)[0] == 400
        assert call("/shopping", cmd, headers)[0] == 200
        assert call("/shopping", cmd, headers)[0] == 409
        assert call("/edit", "X" * 1025, headers)[0] == 403
        assert call("/edit", "{", headers)[0] == 400
        assert call("/edit", json.dumps(dict(id=key, field="hidden", value=True)), headers)[0] == 200
        assert json.loads(call("/catalog")[1])["items"][0]["hidden"]
        def broken(now):
            raise StateStoreError("private database path")
        monkeypatch.setattr(app, "catalog", broken)
        assert call("/catalog") == (503, b"{}")
