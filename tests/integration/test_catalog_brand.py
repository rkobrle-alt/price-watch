"""Ignore misleading brand names even after the page was already discovered."""

from datetime import datetime, timezone

from applications.catalog_monitoring import CatalogMonitoringWorkflow
from core.catalog import ProductReference
from infrastructure.persistence.sqlite import SqliteCatalogStore
from infrastructure.providers.lidl import LidlParksideCatalog
from tests.unit.catalog_monitoring.test_workflow import _Catalog, _Synchronizer


def test_playtive_never_takes_a_slot_even_when_due(tmp_path):
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    provider = LidlParksideCatalog.id
    toy = ProductReference(provider, "p100387321",
        "https://www.lidl.cz/p/playtive-drevene-choditko-sekacka-parkside-s-aktivitami/p100387321")
    tool = ProductReference(provider, "p123", "https://www.lidl.cz/p/parkside-performance-tool/p123")
    path = tmp_path / "catalog.sqlite3"
    SqliteCatalogStore(path).record_discovery((toy, tool), now)
    store = SqliteCatalogStore(path)
    workflow = CatalogMonitoringWorkflow(
        _Catalog([]), store, store, _Synchronizer([]), provider, 1,
        accepts_url=LidlParksideCatalog.accepts_brand_prefix,
        due_urls=lambda _: {toy.url},
    )
    assert workflow.run((), now, False).refresh_references == (tool,)
    assert len(store.list_entries(provider)) == 2
