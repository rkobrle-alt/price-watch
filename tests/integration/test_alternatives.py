"""Exercise comparisons against observed Czech title patterns and real SQLite."""

from dataclasses import replace
from datetime import timedelta

from core.domain import Currency
from core.shopping import alternatives
from infrastructure.dashboard import Dashboard
from infrastructure.persistence.sqlite import SqliteStateStore
from infrastructure.providers.lidl import LidlWatchPreferenceSource
from tests.unit.pricing.test_price_history import observation, NOW

TOOL = "Aku vrtací šroubovák PABS 20-Li I9 – bez akumulátoru a nabíječky"
ALT = "PARKSIDE PERFORMANCE® Aku vrtací šroubovák PABSP 20 Li C4 – bez akumulátoru a nabíječky"


def sample(key, name, amount="100", **kw):
    s = observation(amount, identifier=key, **kw)
    return replace(s, product=replace(s.product, name=name))


def test_exclude_incompatible_and_stale():
    tool = sample(1, TOOL)
    rows = (tool, sample(2, ALT, days=2), sample(3, ALT, currency=Currency.EUR),
            sample(4, ALT.replace("20 Li", "12 Li")), sample(5, "Sada bitů pro vrtací šroubovák"),
            sample(6, TOOL + " / Aku pila"), sample(7, ALT + " - rozbaleno"),
            sample(8, "Sada"), sample(9, ALT, timestamp=NOW + timedelta(seconds=1)),
            sample(10, "Aku příklepová vrtačka PSB 20-Li C3"))
    assert tool.product.id not in alternatives(rows, NOW)


def test_comparison_explains_drives_pack_and_missing_platform():
    tool = sample(1, TOOL)
    rows = (tool, sample(2, ALT, "79.90"), sample(3, "Aku vrtací šroubovák PBSA 20 F5, 2 Ah"),
            sample(4, "Elektrický vrtací šroubovák"), sample(5, "Aku vrtací šroubovák"))
    matches = alternatives(rows, NOW)[tool.product.id]
    assert matches[0]["difference"] == "20.10" and "20 V" in matches[0]["reason"]
    assert len(matches) == 4 and all(x["similar"] and x["difference"] is None for x in matches[1:])
    assert any("balení" in x["reason"] for x in matches)
    assert any("pohon" in x["reason"] for x in matches)
    assert any("napětí" in x["reason"] for x in matches)
    unknown = sample(6, "Aku pila ocaska")
    other = sample(7, "Aku pila ocaska PSS 20-Li B2")
    assert "obsah" in alternatives((unknown, other), NOW)[unknown.product.id][0]["reason"]


def test_order_limit_and_unavailable_source():
    rows = tuple(sample(i, "Organizér na šrouby", str(100-i)) for i in range(1, 10))
    result = alternatives(rows, NOW)
    assert len(result[rows[0].product.id]) == 5
    assert result[rows[0].product.id][0]["difference"] == "8"
    out = sample(10, "Organizér na šrouby", available=False)
    assert alternatives((out, rows[0]), NOW) == {out.product.id: [
        dict(id=str(rows[0].product.id.value), reason="Stejný typ podle názvu", similar=False, difference=None)]}


def test_dashboard_hiding_removes_both_directions(tmp_path):
    path = tmp_path / "catalog.sqlite3"
    store = SqliteStateStore(path)
    app = Dashboard(path, store, LidlWatchPreferenceSource())
    first, second = sample(1, TOOL), sample(2, ALT, "75")
    store.save(first)
    store.save(second)
    rows = app.catalog(NOW)["items"]
    assert rows[0]["alternatives"][0]["id"] == rows[1]["id"]
    app.edit(dict(id=rows[1]["id"], field="hidden", value=True))
    assert all(not x["alternatives"] for x in app.catalog(NOW)["items"])
    assert store.history(second.product.id) == (second,)
