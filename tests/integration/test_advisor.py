"""Persisted settings and significant historical drops."""

from datetime import timedelta

import pytest

from infrastructure.homeassistant import HomeAssistantRequestRejectedError
from tests.integration.test_assistant import toggle
from tests.integration.test_smart_alerts import NOW, setup_alerts, baseline, snap


def test_settings_are_revision_checked_and_reversible(tmp_path):
    store, app, _, _ = setup_alerts(tmp_path)
    item = snap(100)
    store.save(item)
    key = str(item.product.id.value)

    def send(action, **fields):
        revision = app.shopping.view(NOW)["revision"]
        return app.shopping.view(NOW, dict(action=action, revision=revision, id=key, **fields))

    with pytest.raises(ValueError):
        send("shipping")
    rates = send("shipping", lidl=dict(fee="79"), hometrio=dict(fee="99", free="1500"))
    assert rates["shipping"]["hometrio"]["free"] == "1500"
    confirmed = send("system", qty=1, family="12", kind="tool")
    assert confirmed["systems"][key] == "12" and "gear" not in confirmed
    with pytest.raises(ValueError):
        send("own", qty=1, family="40", kind="battery")
    send("own", qty=2, family="20", kind="battery")
    assert app.shopping.view(NOW)["gear"][key]["qty"] == 2
    assert not send("disown")["gear"]
    with pytest.raises(ValueError):
        send("disown")
    assert "shipping" not in send("resetShipping")


def test_historical_discount_without_sale_label(tmp_path):
    store, app, client, check = setup_alerts(tmp_path)
    baseline(store)
    toggle(app, "favorite")
    toggle(app, "record", False)
    check(snap(55, original_price=None))
    check(snap(54, NOW + timedelta(minutes=2), original_price=None))
    assert len(client.calls) == 1
    assert "45 % pod obvyklou cenou" in client.calls[0][2]["title"]


def test_minor_record_and_rejected_alert(tmp_path):
    store, app, client, check = setup_alerts(tmp_path)
    baseline(store)
    toggle(app, "record")
    check(snap(90))
    check(snap(89, NOW + timedelta(minutes=1)))
    assert len(client.calls) == 1
    client.failure = HomeAssistantRequestRejectedError("rejected")
    check(snap(85, NOW + timedelta(minutes=2)))
    client.failure = None
    check(snap(84, NOW + timedelta(minutes=3)))
    assert len(client.calls) == 3
