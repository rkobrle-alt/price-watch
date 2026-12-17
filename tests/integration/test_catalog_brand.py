"""Ignore misleading brand names even after the page was already discovered."""

from datetime import datetime, timezone

from applications.catalog_monitoring import CatalogMonitoringWorkflow
from core.catalog import ProductReference
from infrastructure.persistence.sqlite import SqliteCatalogStore
from infrastructure.dashboard.diagnostics import _Diagnostics
from infrastructure.providers.lidl import LidlParksideCatalog, LidlParksideProvider, LidlWatchPreferenceSource
from tests.integration.test_diagnostics import finish
from tests.unit.providers.fixtures import FakeHttpClient, product_data, product_html
from tests.unit.catalog_monitoring.test_workflow import _Catalog, _Synchronizer


def test_playtive_never_takes_a_slot_even_when_due(tmp_path):
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    provider = LidlParksideCatalog.id
    toy = ProductReference(provider, "p100387321",
        "https://www.lidl.cz/p/playtive-drevene-choditko-sekacka-parkside-s-aktivitami/p100387321")
    tool = ProductReference(provider, "p123", "https://www.lidl.cz/p/parkside-performance-tool/p123")
    path = tmp_path / "catalog.sqlite3"
    toys = (toy, ProductReference(provider, "p100413010",
            "https://www.lidl.cz/p/lupilu-detske-naradi-parkside/p100413010"),
            ProductReference(provider, "p100412785",
            "https://www.lidl.cz/p/lupilu-detska-kuchynka-detsky-dilensky-ponk-parkside/p100412785"))
    SqliteCatalogStore(path).record_discovery((*toys, tool), now)
    store = SqliteCatalogStore(path)
    workflow = CatalogMonitoringWorkflow(
        _Catalog([]), store, store, _Synchronizer([]), provider, 1,
        accepts_url=LidlParksideCatalog.accepts_brand_prefix,
        due_urls=lambda _: {t.url for t in toys},
    )
    assert workflow.run((), now, False).refresh_references == (tool,)
    assert len(store.list_entries(provider)) == 4
    prefs = LidlWatchPreferenceSource(favorite_urls=tuple(t.url for t in toys) + (tool.url,))
    fresh = SqliteCatalogStore(tmp_path / "fresh.sqlite3")
    seeded = CatalogMonitoringWorkflow(
        _Catalog([]), fresh, fresh, _Synchronizer([]), provider, 10,
        seed_references=prefs.seed_references(), accepts_url=LidlParksideCatalog.accepts_brand_prefix,
    )
    assert seeded.run((), now, False).refresh_references == (tool,)
    assert [entry.reference for entry in fresh.list_entries(provider)] == [tool]
    diag = _Diagnostics(path)
    diag.begin(now)
    diag.state["queue"] = {r.url: [now.isoformat(), 1] for r in (*toys, tool)}
    finish(diag)
    diag.begin(now)
    assert diag.due(now) == {tool.url}


def test_foreign_brand_on_plausible_url_does_not_retry_other_errors_still_do(tmp_path):
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    urls = ("https://www.lidl.cz/p/parkside-toy/p101", "https://www.lidl.cz/p/parkside-tool/p102")
    client = FakeHttpClient({urls[0]: product_html(product_data(brand="LUPILU®")), urls[1]: "broken"})
    result = LidlParksideProvider(urls, client, lambda: now).fetch()
    diag = _Diagnostics(tmp_path / "catalog.sqlite3")
    diag.begin(now)
    refs = LidlWatchPreferenceSource(favorite_urls=urls).seed_references()
    diag.observe(refs, result.products, result.errors, now)
    assert set(diag.state["queue"]) == {urls[1]}
    assert diag.stats["foreign_brand"] == diag.stats["malformed"] == 1
    assert diag.stats["network"] == 0
