"""Receipt integrity, bounded local recognition and real ledger updates."""

import subprocess
from unittest.mock import Mock

import pytest

from infrastructure.dashboard import receipts
from tests.integration.test_smart_alerts import NOW, setup_alerts, baseline, snap


def test_scan_is_bounded_and_releases_lock(monkeypatch):
    runner = Mock(return_value=Mock(stdout="Účtenka".encode()))
    monkeypatch.setattr(receipts.subprocess, "run", runner)
    raster = b"\x00 \x00 " + bytes(1024)
    for bad in (b"", raster[:-1], raster + b"x"):
        with pytest.raises(ValueError):
            receipts._scan(bad)
    with receipts._LOCK, pytest.raises(OSError):
        receipts._scan(raster)
    runner.side_effect = subprocess.TimeoutExpired("ocr", 30)
    with pytest.raises(OSError):
        receipts._scan(raster)
    runner.side_effect = None
    assert receipts._scan(raster)["text"] == "Účtenka"
    assert runner.call_args.kwargs["input"] == b"P5\n32 32\n255\n" + bytes(1024)


def test_one_revision_exact_total_and_no_partial_import(tmp_path):
    store, app, _, _ = setup_alerts(tmp_path)
    baseline(store)
    tool = snap(80)
    store.save(tool)
    key = str(tool.product.id.value)
    view = app.shopping.view
    before = view(NOW, dict(action="list", revision=0, id=key, qty=2))
    rows = [dict(id=key, paid="159.90", qty=2), dict(id="", name="Vrut", paid="10.10", qty=1)]
    cmd = dict(action="receipt", revision=1, id="scan", shop="Lidl", day=before["today"], total="170", rows=rows)
    for change in (dict(shop=""),dict(day="2099-01-01"),dict(total="169"),dict(rows=[]),
                   dict(rows=rows*31),dict(rows=[None]),dict(rows=[dict(rows[0],qty=True)]),
                   dict(rows=[rows[0],dict(rows[1],name="")]),dict(rows=[rows[0],dict(rows[1],id="bad")])):
        with pytest.raises(ValueError):
            view(NOW, dict(cmd, **change))
        assert view(NOW) == before
    result = view(NOW,cmd)
    assert result["revision"] == 2 and not result["items"]
    a,b = result["entries"]
    assert a["baseline"] == "200.00" and b["baseline"] is None
    assert a["receipt"] == b["receipt"] and a["shop"] == "Lidl"
    assert float(result["totals"][before["today"][:7]]["spent"]) == 170
    with pytest.raises(FileExistsError):
        view(NOW,dict(cmd,revision=2,rows=rows[::-1]))
    assert view(NOW,dict(action="undo",revision=2,id=a["key"]))["items"] == before["items"]
    assert len(view(NOW,dict(cmd,revision=3,number="2"))["entries"]) == 3
