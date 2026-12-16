"""Upcoming campaign ingestion, first page identity and HTML images."""

import json
from datetime import datetime, timedelta, UTC
from html import escape
from unittest.mock import Mock

from core.catalog import ProductReference
from infrastructure.dashboard import events, weekly
from infrastructure.http import HttpClientError
from infrastructure.persistence.sqlite import SqliteCatalogStore
from infrastructure.providers.lidl import LidlParksideCatalog
from tests.integration.test_smart_alerts import snap, setup_alerts, URL

NOW = datetime(2026, 12, 29, 10, tzinfo=UTC)
HOME = '<div headline="Do dílny" subheadline="V prodejnách od 2. 1." href="/c/dilna/a123">'
PHOTO = "https://www.lidl.cz/assets/tool.jpg"


def grid(**changes):
    item = dict(fullTitle="PARKSIDE <Drill>", canonicalUrl=URL, image=PHOTO,
                storeStartDate=datetime(2027, 1, 1, 23, tzinfo=UTC).timestamp(),
                storeEndDate=datetime(2027, 1, 7, 22, tzinfo=UTC).timestamp(),
                price=dict(price=99.9, startDate="2027-01-01T23:00Z", currencyCode="CZK",
                           variantsHaveDifferentPrices=False))
    item.update(changes)
    return '<div data-grid-data="' + escape(json.dumps(item)) + '">'


def test_new_and_future_are_distinct(tmp_path):
    store, app, client, _ = setup_alerts(tmp_path)
    product = snap(80, NOW, image_url=PHOTO)
    store.save(product)
    catalog = SqliteCatalogStore(app.path)
    for i, url in enumerate([URL+"1", URL]):
        ref = ProductReference(LidlParksideCatalog.id, url.split("/")[-1], url)
        catalog.record_discovery((ref,), NOW - timedelta(days=2-i))
    app.campaign_client = Mock()
    app.campaign_client.get.side_effect = [HOME + HOME, grid() + grid()]
    app.scheduled(NOW, client)
    app.scheduled(NOW + timedelta(minutes=5), client)
    assert app.campaign_client.get.call_count == 2
    data = app.catalog(NOW)
    assert data["items"][0]["firstSeen"] == (NOW-timedelta(days=1)).isoformat()
    event, = data["calendar"]["events"]
    assert event["start"] == "2027-01-02" and event["online"] == 99.9
    html = weekly._report(app, NOW)[1]
    assert html.count('src="' + PHOTO + '"') == 2 and "&lt;Drill&gt;" in html
    assert "Novinky za 7 dní" in html and "Chystá se" in html and "99.9 Kč" in html
    app.campaign_client.get.side_effect = [HOME, grid(price=None)]
    events._refresh(app, NOW + timedelta(hours=6))
    dated = weekly._report(app, NOW + timedelta(hours=6))[1]
    assert "Chystá se" in dated and "e-shop od" not in dated
    assert not app.catalog(NOW + timedelta(days=6))["items"][0]["firstSeen"]
    app.edit(dict(id=str(product.product.id.value), field="hidden", value=True))
    assert not app.catalog(NOW)["calendar"]["events"]
    assert "Chystá se" not in weekly._report(app, NOW)[1]
    assert len(store.history(product.product.id)) == 1
    assert "<img" not in weekly._tile("txt", "javascript:alert(1)", "name")


def test_dates_and_fallbacks(tmp_path, monkeypatch):
    _, app, _, _ = setup_alerts(tmp_path)
    today = NOW.date()
    assert not events._campaigns(HOME.replace("2. 1.", "12. 4.") + HOME.replace("/c/", "https://other.invalid/c/"), today)
    assert not list(events._offers(grid(fullTitle="Other") + grid(storeEndDate=1) +
                                   grid(canonicalUrl="https://other.invalid/") + grid(storeStartDate=None), today, app.zone))
    alt = dict(price=70, currencyCode="CZK", variantsHaveDifferentPrices=False, startDate="2026-12-01T00:00Z")
    first, second = list(events._offers(grid(price=alt, image=None)+grid(price=None),today,app.zone))
    assert not first["online"] and not first["image"] and not second["online"]
    client = app.campaign_client = Mock()
    client.get.side_effect = [HOME, grid(), HttpClientError("timeout"), "bad"]
    events._refresh(app, NOW)
    events._refresh(app, NOW+timedelta(hours=7))
    assert events._calendar(app, NOW+timedelta(hours=7), set())["status"] == "cached"
    events._refresh(app, NOW+timedelta(hours=8))
    assert not events._calendar(app, NOW+timedelta(days=1), set())["events"]
    file = app.path.with_name("campaigns.json")
    file.write_text('{"events":1}')
    assert not events._cached(file)
    client.get.side_effect = HttpClientError("broken")
    monkeypatch.setattr(events, "_write", Mock(side_effect=OSError()))
    events._refresh(app, NOW)
