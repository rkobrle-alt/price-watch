"""Recovery scheduling, independent health evidence and migration backups."""

import sqlite3
from contextlib import closing
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.provider import ProviderTransportError, ProviderProductNotFoundError, ProviderDataError
from core.recovery import retry_batch
from infrastructure.dashboard.diagnostics import _Diagnostics
from infrastructure.homeassistant import HomeAssistantError
from infrastructure.persistence.sqlite.database import SqliteDatabase, SqlitePersistenceError, _backup_before_upgrade
from tests.unit.homeassistant_app.helpers import TIMESTAMP as NOW
from tests.unit.persistence.sqlite_helpers import create_reference
from tests.unit.persistence.test_sqlite_migration import _create_version_one_database

HEALTH = SimpleNamespace(status=SimpleNamespace(value="ok"),last_digest_delivery=None)
REFS = tuple(create_reference(f"p{i}") for i in range(10))


def finish(d, client=None):
    return d.finish(client or Mock(), "test", HEALTH, "already_sent", True)


def test_durable_retry_budget_and_success(tmp_path):
    path = tmp_path / "catalog.sqlite3"
    d = _Diagnostics(path)
    assert d.report() == {"history":[]}
    d.observe((), (), (), NOW)
    assert not d.begin(NOW)
    missing = ProviderProductNotFoundError("gone", REFS[7].url)
    d.observe(REFS[7:], (), (missing,ProviderTransportError(),ProviderDataError()), NOW)
    assert finish(d)
    d = _Diagnostics(path)
    later = NOW + timedelta(minutes=5)
    assert not d.begin(later)
    assert not d.due(NOW)
    due = d.due(later)
    assert due == {REFS[8].url,REFS[9].url}
    assert retry_batch(REFS, due, 5) == (REFS[8], *REFS[:4])
    assert retry_batch(REFS, due, 2) == REFS[:2]
    d.observe(REFS[8:], (REFS[8],), (ProviderTransportError(),), later)
    assert d.stats["recovered"] == 1
    assert not d.due(later + timedelta(minutes=19))
    at = later + timedelta(minutes=20)
    assert d.due(at) == {REFS[9].url}
    d.observe(REFS[9:], (), (ProviderTransportError(),), at)
    assert d.stats["exhausted"] == 1
    assert not d.due(at + timedelta(days=2))
    assert finish(d)
    assert d.report()["history"][1]["removed"] == 1


def test_catalog_loss_preserves_baseline_and_resolves_once(tmp_path):
    d = _Diagnostics(tmp_path/"db")
    client = Mock()
    d.begin(NOW)
    d.discovery(100, False, NOW)
    finish(d,client)
    d.begin(NOW)
    d.discovery(70, False, NOW)
    finish(d,client)
    assert d.stats["abnormal"] and d.stats["baseline"] == 100
    assert client.call_service.call_args.args[1] == "create"
    assert not d.begin(NOW + timedelta(minutes=14))
    finish(d,client)
    assert client.call_service.call_count == 1
    at = NOW + timedelta(minutes=15)
    assert d.begin(at)
    d.discovery(60, False, at)
    finish(d,client)
    assert not d.begin(at + timedelta(minutes=59))
    assert d.begin(at + timedelta(hours=1))
    d.discovery(99, False, at + timedelta(hours=1))
    finish(d,client)
    assert d.stats["status"] == "ok" and d.stats["baseline"] == 99
    assert client.call_service.call_args.args[1] == "dismiss"
    d.discovery(0, True, at)
    assert d.state["discovery_error"] and d.state["baseline"] == 99


def test_layout_warning_and_diagnostic_errors_are_isolated(tmp_path):
    d = _Diagnostics(tmp_path/"db")
    client = Mock()
    for bad in ["[]", '{"history":[],"queue":{"x":["2026-10-10",9]}}']:
        d.file.write_text(bad)
        assert not d.begin(NOW)
    client.call_service.side_effect = HomeAssistantError("offline")
    client.set_state.side_effect = HomeAssistantError("offline")
    d.observe(REFS[:3], (), (ProviderDataError(),)*3, NOW)
    assert not finish(d,client)
    assert d.report()["history"][0]["possible_layout_change"]
    for i in range(13):
        d.begin(NOW+timedelta(days=i+2))
        finish(d)
    assert len(d.report()["history"]) == 12 and not d.stats["queued"]


def test_backup_precedes_migration_and_is_readable(tmp_path):
    path = tmp_path/"catalog.sqlite3"
    _create_version_one_database(path)
    with closing(SqliteDatabase(path,5).open()) as current:
        assert current.execute("pragma user_version").fetchone() == (9,)
    backup, = (tmp_path/"migration-backups").glob("*.sqlite3")
    with closing(sqlite3.connect(backup)) as old:
        assert old.execute("pragma user_version").fetchone() == (1,)
        assert old.execute("select count(*) from observations").fetchone()[0] > 0


def test_unverified_backup_never_commits(tmp_path, monkeypatch):
    copy = Mock()
    copy.execute.return_value.fetchall.return_value = [("error",)]
    monkeypatch.setattr(sqlite3,"connect",lambda path:copy)
    with pytest.raises(SqlitePersistenceError):
        _backup_before_upgrade(Mock(), tmp_path/"db", 8)
    assert not list((tmp_path/"migration-backups").iterdir())


def test_real_rotation_prioritizes_failed_url_after_restart(tmp_path):
    from uuid import uuid4
    from applications.homeassistant import parse_homeassistant_options
    from applications.homeassistant.composition import _compose_homeassistant
    from core.catalog import ProductReference
    from infrastructure.providers.lidl import LidlParksideProvider
    from infrastructure.http import HttpClientError
    from tests.integration.test_homeassistant_app import _page
    from tests.unit.homeassistant_app.helpers import create_options
    config = parse_homeassistant_options(create_options(
        catalog_enabled=True, product_urls=[], catalog_batch_size=5,
        individual_notifications_enabled=False), tmp_path)
    refs = tuple(ProductReference(LidlParksideProvider.id, f"p{i}",
        f"https://www.lidl.cz/p/test/p{i}") for i in range(100,115))
    for step in (0,1):
        now = NOW + timedelta(minutes=5 * step)
        app = _compose_homeassistant(config, "token", lambda:now, uuid4)
        diag = app.dashboard.diagnostics
        diag.begin(now)
        workflow = app.catalog_workflow
        workflow._catalog = Mock()
        workflow._catalog.discover.return_value = refs
        text = Mock()
        def fetch(url):
            if not step and url == refs[0].url:
                raise HttpClientError("timeout")
            return _page(price="80", availability="InStock").replace("PARKSIDE-HA-100", url.rsplit("/", 1)[1])
        text.get.side_effect = fetch
        workflow._batch_synchronizer._http_client = text
        result = workflow.run((), now, not step)
        assert len(result.refresh_references) == text.get.call_count == 5
        assert result.refresh_references[0] == refs[0]
        assert diag.stats["recovered"] == step
        assert finish(diag)
