"""Price episode tests with real persisted observations and a recording HA client."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from applications.catalog_monitoring import CatalogMonitoringWorkflow
from applications.homeassistant import parse_homeassistant_options
from applications.homeassistant.composition import _compose_homeassistant
from core.configuration import ConfigurationError
from core.domain import Percentage, Currency, Money
from core.pricing import PriceValueRating as Rating
from core.smart_alerts import AlertState, decide_alert
from core.state import StateSnapshot
from core.watch import DigestWatchPolicy, DigestWatchPreferences, WatchProductPreference
from infrastructure.dashboard import Dashboard
from infrastructure.homeassistant import HomeAssistantError, HomeAssistantRequestRejectedError
from infrastructure.notifications.homeassistant import HomeAssistantDailyDiscountDigestChannel
from infrastructure.persistence.sqlite import SqliteStateStore
from infrastructure.providers.lidl import LidlWatchPreferenceSource, LidlParksideProvider
from infrastructure.smart_alerts import SmartAlerts
from tests.unit.catalog_monitoring.test_workflow import _Catalog, _Store, _Synchronizer
from tests.unit.homeassistant.test_notification_channel import RecordingClient
from tests.unit.homeassistant_app.helpers import create_options
from tests.unit.homeassistant_app.test_catalog_composition import _TextClient
from tests.unit.notifications.test_personal_watch import product
from tests.unit.persistence.sqlite_helpers import CATALOG_PROVIDER_ID, create_reference
from tests.unit.pricing.test_price_history import NOW
from tests.unit.providers.test_watch_preferences import URL

LIMIT = Percentage(Decimal(40))


def snap(amount, at=NOW, **changes):
    p = product(price=str(amount), discount=str(100 - amount))
    return StateSnapshot(replace(p, provider_id=LidlParksideProvider.id, url=URL, **changes), at)


def setup_alerts(tmp_path, target=None, *, html=True):
    path = tmp_path / "catalog.sqlite3"
    store = SqliteStateStore(path)
    targets = () if target is None else ((URL, Money(Decimal(target), Currency.CZK)),)
    dashboard = Dashboard(path, store, LidlWatchPreferenceSource(target_prices=targets))
    client = RecordingClient()
    channel = HomeAssistantDailyDiscountDigestChannel(client, "notify.test", "Price Watch", html_enabled=html)
    def check(s):
        store.save(s)
        SmartAlerts(path, dashboard, channel, LIMIT).process((s, s), s.timestamp)
    return store, dashboard, client, check


def baseline(store):
    for day in range(8, 0, -1):
        store.save(snap(100, NOW - timedelta(days=day)))


def test_combined_hit_once_across_restart_and_new_crossing(tmp_path):
    store, dashboard, client, check = setup_alerts(tmp_path, "60.00")
    baseline(store)
    check(snap(60))
    assert len(client.calls) == 1
    domain, action, payload = client.calls[0]
    assert (domain, action) == ("smtp", "send_message")
    assert "Cílová cena dosažena i mimořádná sleva" in payload["title"]
    assert "Cíl dosažen" in payload["html"] and "Denní výběr" not in payload["html"]
    for i, price in enumerate([60, 55, 55], 1):
        check(snap(price, NOW + timedelta(minutes=i)))
    assert len(client.calls) == 1
    check(snap(90, NOW + timedelta(minutes=5)))
    check(snap(50, NOW + timedelta(minutes=6)))
    assert len(client.calls) == 2
    assert dashboard.target_ids() == {"p100123"}


def test_target_without_reference_dashboard_changes_and_hidden(tmp_path):
    store, dashboard, client, check = setup_alerts(tmp_path, html=False)
    assert dashboard.target_ids() == set()
    item = snap(80, original_price=None)
    store.save(item)
    key = str(item.product.id.value)
    dashboard.edit(dict(id=key, field="target", value="80"))
    dashboard.edit(dict(id=key, field="hidden", value=True))
    assert not dashboard.target_ids()
    check(item)
    assert client.calls == []
    dashboard.edit(dict(id=key, field="hidden", value=False))
    check(item)
    assert client.calls[0][0] == "notify"
    assert "Cíl 80 CZK" in client.calls[0][2]["message"]
    dashboard.edit(dict(id=key, field="target", value="80.00"))
    check(item)
    assert len(client.calls) == 1
    dashboard.edit(dict(id=key, field="target", value=None))
    check(item)
    assert not dashboard.target_ids()
    dashboard.file.write_text("{")
    assert not dashboard.target_ids()


@pytest.mark.parametrize("failure,expected", [(HomeAssistantError("uncertain"), 1),
                                             (HomeAssistantRequestRejectedError("rejected"), 2)])
def test_discount_failure_retry_only_for_proven_rejection(tmp_path, failure, expected):
    store, dashboard, client, check = setup_alerts(tmp_path)
    baseline(store)
    client.failure = failure
    check(snap(60))
    client.failure = None
    check(snap(60, NOW + timedelta(minutes=5)))
    check(snap(60, NOW + timedelta(minutes=10)))
    assert len(client.calls) == expected
    assert client.calls[-1][2]["title"].endswith("Mimořádná sleva")


def test_no_backfill_no_short_history_and_fail_closed_ledger(tmp_path):
    store, dashboard, client, check = setup_alerts(tmp_path)
    baseline(store)
    store.save(snap(60, NOW - timedelta(minutes=1)))
    check(snap(60))
    assert client.calls == []
    ledger = tmp_path / "smart-alerts.json"
    ledger.write_text("[]")
    check(snap(45, NOW + timedelta(minutes=1)))
    assert client.calls == [] and ledger.read_text() == "[]"


def test_invalid_evidence_and_categories_cannot_trigger():
    item = snap(60)
    old = snap(100, NOW - timedelta(minutes=5))
    policy = DigestWatchPolicy(DigestWatchPreferences())
    for now in [NOW - timedelta(seconds=1), NOW + timedelta(hours=1, seconds=1)]:
        assert not decide_alert(item, old, policy, LIMIT, Rating.EXCELLENT, now, AlertState()).deal
    for rating in [Rating.GOOD, Rating.INSUFFICIENT_HISTORY, Rating.UNVERIFIED]:
        assert not decide_alert(item, old, policy, LIMIT, rating, NOW, AlertState()).deal
    assert not decide_alert(snap(61), old, policy, LIMIT, Rating.EXCELLENT, NOW, AlertState()).deal
    assert not decide_alert(snap(60, availability=False), old, policy, LIMIT, Rating.EXCELLENT, NOW, AlertState()).deal
    wrong = WatchProductPreference(item.product.id, target_price=Money(Decimal(80), Currency.EUR))
    rule = DigestWatchPolicy(DigestWatchPreferences((wrong,)))
    assert not decide_alert(item, None, rule, LIMIT, None, NOW, AlertState()).target
    from core.watch import WatchCategoryRule
    filtered = DigestWatchPolicy(DigestWatchPreferences((), (WatchCategoryRule("tools", ("pila",)),), ("tools",)))
    assert not decide_alert(item, old, filtered, LIMIT, Rating.EXCELLENT, NOW, AlertState()).deal


def test_priority_batch_keeps_catalog_rotation():
    calls = []
    refs = tuple(create_reference(f"p{i}") for i in range(6))
    store = _Store(calls, refresh_references=refs)
    def batch(size):
        return CatalogMonitoringWorkflow(_Catalog(calls), store, store, _Synchronizer(calls),
            CATALOG_PROVIDER_ID, size, priority_ids=lambda: {"p4", "p5"}).run((), NOW, False).refresh_references
    assert batch(5) == (refs[4], *refs[:4])
    assert batch(1) == refs[:1]


@pytest.mark.parametrize("extra", [{"smart_alerts_enabled":"true"}, {"exceptional_discount_percent":True},
    {"exceptional_discount_percent":0}, {"exceptional_discount_percent":101}, {"smart_alerts_enabled":True}])
def test_config_validation(tmp_path, extra):
    with pytest.raises(ConfigurationError):
        parse_homeassistant_options(create_options(**extra), tmp_path)


def test_composed_catalog_and_digest_refresh_share_one_claim(tmp_path):
    options = create_options(catalog_enabled=True, product_urls=[], daily_digest_enabled=True,
                             smart_alerts_enabled=True, individual_notifications_enabled=False,
                             target_prices=[{"url":URL,"amount":"999.90"}])
    config = parse_homeassistant_options(options, tmp_path)
    app = _compose_homeassistant(config, "token", lambda: NOW, uuid4)
    sync = app.catalog_workflow._batch_synchronizer
    sync._http_client = _TextClient()
    client = RecordingClient()
    sync._smart_alerts.channel._client = client
    result = app.catalog_workflow.run((), NOW, False)
    assert len(client.calls) == 1
    app.daily_digest_workflow._product_refresher.refresh((result.synchronization.snapshots[0].product,), NOW)
    assert len(client.calls) == 1
