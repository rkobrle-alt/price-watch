"""Retailer listing, refresh and exact model regression tests."""

import json
from datetime import timedelta
from unittest.mock import Mock

import pytest

from core.domain import Currency
from core.shopping import compare_stores
from infrastructure.dashboard import shops
from infrastructure.http import HttpClientError
from tests.integration.test_alternatives import sample, TOOL, NOW
from tests.integration.test_smart_alerts import setup_alerts, snap


def page(title=TOOL, stock="Skladem", price="1&nbsp;234,50", path="/p/parkside"):
    return f'''<article class="card"><h4 class="p-i-header"><a href="{path}">PARKSIDE {title}</a></h4>
    <div class="availability av-2">{stock} <small>(1 ks)</small></div>
    <strong class="x price-main">{price} Kč</strong><small>999 Kč bez DPH</small></article>'''


def test_shop_prices_and_exact_identity():
    offer, = shops._listings(page()).values()
    assert offer["price"] == "1234.50"
    source = sample(1, TOOL, "1400")
    result = compare_stores((source,), [offer], NOW)
    assert result[source.product.id][0]["difference"] == "165.50"
    for other in (TOOL.replace("I9", "I8"), TOOL.replace("20", "12"), "Sada s " + TOOL,
                  TOOL + " - rozbaleno", "Vrták pro " + TOOL, TOOL + " / PABS 20 Li B2",
                  TOOL.split(" –")[0] + ", 4 Ah", "Aku pila PABS 20-Li I9"):
        assert not compare_stores((sample(2, other),), [offer], NOW)
    for s in (sample(1, TOOL, days=1), sample(1, TOOL, currency=Currency.EUR),
              sample(1, TOOL, timestamp=NOW + timedelta(seconds=1))):
        assert not compare_stores((s,), [offer], NOW)
    for other in (dict(offer, available=False), dict(offer, name=TOOL.split(" a nabíječky")[0])):
        assert compare_stores((source,), [other], NOW)[source.product.id][0]["difference"] is None
    battery = sample(2, "Akumulátor PAP 204 A1, 4 Ah")
    assert not compare_stores((battery,), [dict(offer, name="Akumulátor 2 Ah PAP 204 A1")], NOW)
    assert not compare_stores((source,), [dict(offer, name="Bez modelu")], NOW)


def test_refresh_lifecycle_and_html(tmp_path, monkeypatch):
    store, app, client, _ = setup_alerts(tmp_path)
    product = snap(80, name=TOOL)
    store.save(product)
    assert not app.catalog(NOW)["items"][0]["shops"]
    app.shop_client = Mock()
    original = iter([page(price="69"), page(stock="Není skladem", path="/p/other"),
                     "", page(price="60"), page(price="60")])
    app.shop_client.get.side_effect = lambda url: next(original) if url.startswith(shops._HOME) else ""
    app.scheduled(NOW, client)
    app.scheduled(NOW + timedelta(minutes=5), client)
    assert app.shop_client.get.call_count == 4
    data = app.catalog(NOW)
    assert data["shops"]["count"] == 2
    a, b = data["items"][0]["shops"]
    assert a["difference"] == "11" and not b["available"] and b["difference"] is None
    later = NOW + timedelta(hours=6)
    app.scheduled(later, client)
    assert app.catalog(later)["shops"]["status"] == "cached"
    assert not app.catalog(NOW + timedelta(days=1))["items"][0]["shops"]
    app.scheduled(later + timedelta(hours=1), client)
    assert app.catalog(later + timedelta(hours=1))["items"][0]["shops"][0]["difference"] == "20"
    app.edit(dict(id=str(product.product.id.value), field="hidden", value=True))
    assert not app.catalog(NOW + timedelta(hours=8))["items"][0]["shops"]
    assert store.history(product.product.id) == (product,)
    file = tmp_path / "shop-prices.json"
    data = json.loads(file.read_text())
    data["offers"][0]["url"] = "https://example.test/p/id"
    file.write_text(json.dumps(data))
    assert not shops._load(file)["offers"]
    app.shop_client.get.side_effect = HttpClientError()
    monkeypatch.setattr(shops, "_write", Mock(side_effect=OSError()))
    shops._refresh_stores(app.path, app.shop_client, NOW)


def test_reject_bad_cards():
    for html in (page(price="0"), page(price="od 99"), page(path="//other.test/p/x"),
                 page(stock="Na dotaz"), "<article>invalid</article>"):
        with pytest.raises(ValueError):
            shops._listings(html)


def brand(price="71.50", stock="InStock"):
    return f'''<div data-micro="product">
      <a href="/naradi/parkside-vrtacka/" class="name" data-micro="url">
      <span data-micro="name" data-testid="productCardName">Parkside {TOOL}</span></a>
      <div data-micro="offer" data-micro-price="{price}" data-micro-price-currency="CZK"
       data-micro-availability="https://schema.org/{stock}">99 Kč bez DPH</div></div>'''


def test_brand_rejects_bad_condition_currency_urls_and_unknown_stock():
    for bad in [brand("0"), brand("12.345"), brand(stock="PreOrder"), brand().replace("CZK", "EUR"),
                brand().replace("/naradi/", "//bad.cz/"), brand().replace("Parkside", "Výprodej"),
                brand().replace("Parkside", "Parkside vystavený kus"), 'data-micro="product"']:
        with pytest.raises(ValueError):
            shops._brand_page(bad, "risesnu")
    assert not next(iter(shops._brand_page(brand(stock="OutOfStock"), "risesnu").values()))["available"]


def test_store_isolation_and_tariffs(tmp_path):
    store, app, client, _ = setup_alerts(tmp_path)
    store.save(snap(80, name=TOOL))
    app.shop_client = Mock()
    app.shop_client.get.side_effect = [page(), page(), brand(), brand("62"),
                                       HttpClientError(), "", brand("59")]
    app.scheduled(NOW, client)
    prices = app.catalog(NOW)["items"][0]["shops"]
    assert [o["difference"] for o in prices[1:]] == ["8.50", "18"]
    assert prices[1]["url"].startswith("https://www.risesnu.cz/")
    assert prices[2]["url"].startswith("https://www.nejlevnejsizbozi.cz/")
    later = NOW + timedelta(hours=6)
    app.scheduled(later, client)
    offers, state = shops._store_data(app.path, later)
    assert state["sources"]["risesnu"]["status"] == "cached"
    assert [o["status"] for o in offers] == ["cached", "cached", "ok"]
    assert offers[-1]["price"] == "59"
    tariff = {"fee":"49","free":"999"}
    saved = app.shopping.view(NOW, dict(action="shipping", revision=0, id="rates",
        lidl=tariff, hometrio=tariff, risesnu=tariff, nejlevnejsizbozi=tariff))
    assert len(saved["shipping"]) == 4
