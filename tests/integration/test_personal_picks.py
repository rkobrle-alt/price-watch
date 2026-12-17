"""Receipt-driven ranking, dashboard, undo and weekly mail."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

from core.domain import Currency, Percentage
from core.shopping import personal_picks
from core.watch import DigestWatchPolicy, DigestWatchPreferences
from infrastructure.dashboard.weekly import _report
from tests.integration.test_alternatives import NOW, sample, TOOL
from tests.integration.test_smart_alerts import setup_alerts, snap


def test_receipts_change_catalog_and_weekly_until_undo(tmp_path):
    store, app, client, _ = setup_alerts(tmp_path)
    drill = snap(80, name=TOOL)
    bits = sample(33, "Sada vrtáků <HSS>", "45")
    bits = replace(bits, product=replace(bits.product, url="https://www.lidl.cz/p/parkside-vrtaky/p12345"))
    store.save(drill)
    store.save(bits)
    key = str(drill.product.id.value)
    other = str(bits.product.id.value)
    def read():
        return app.catalog(NOW)["recommendations"]
    assert not read()["personal"]
    app.shopping.view(NOW, dict(action="list", revision=0, id=key, qty=1))
    assert not read()["personal"]
    result = app.shopping.view(NOW, dict(action="buy", revision=1, id=key, qty=1, paid="80", day="2026-11-19"))
    assert list(read()["picks"]) == [other]
    html = _report(app, NOW)[1]
    assert "Pro vás podle nákupů" in html and "&lt;HSS&gt;" in html and "vrtání" in html
    app.edit(dict(id=other, field="hidden", value=True))
    assert not read()["picks"]
    app.edit(dict(id=other, field="hidden", value=False))
    app.shopping.view(NOW, dict(action="budget", revision=2, id="2026-11", amount="124.99"))
    assert read()["remaining"] == "44.99" and not read()["picks"]
    app.shopping.view(NOW, dict(action="undo", revision=3, id=result["entries"][0]["key"]))
    assert not read()["personal"] and "Pro vás podle nákupů" not in _report(app, NOW)[1]
    assert not client.calls
    app.shopping.file.write_text("{", "utf8")
    assert read() is None


def test_frequency_freshness_exclusions_and_fallback():
    policy = DigestWatchPolicy(DigestWatchPreferences())
    ledger = dict(today="2026-11-19", totals={"2026-11":{"remaining":None}}, entries=[])
    def receipt(age, title):
        return dict(id="old", day=(NOW-timedelta(days=age)).date().isoformat(), name=title)
    def picks(rows):
        return personal_picks(rows, policy, ledger, NOW)["picks"]
    drill = sample(1, "Sada bitů")
    garden = sample(2, "Zahradní lopatka")
    first = str(drill.product.id.value)
    second = str(garden.product.id.value)
    rows = (garden, drill, sample(3,"Aku šroubovák PABS 20 Li I9"), sample(4,"Triko"),
            sample(5,"Sada bitů"),sample(6,"Sada bitů 2",days=1),
            sample(7,"Vrtáky",available=False),sample(8,"Vrtáky",currency=Currency.EUR),
            sample(9, "Vrtáky - rozbaleno"))
    ledger["entries"] = [receipt(2, TOOL),receipt(60,"Sekačka"),receipt(180,"Pracovní kalhoty")]
    assert list(picks(rows)) == [first,second]
    ledger["entries"].extend([receipt(91,"Sekačka"),receipt(95,"Sekačka")])
    assert list(picks(rows)) == [second, first]
    ledger["entries"] = [receipt(180, TOOL)]
    full = replace(drill, product=replace(drill.product, discount_percent=Percentage(Decimal(0))))
    assert not picks((full,))
    assert len(picks(tuple(sample(i, f"Tool {i}") for i in range(1,20)))) == 10
