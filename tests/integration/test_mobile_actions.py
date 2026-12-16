"""Companion delivery, episode isolation, and trusted local preference writes."""

import json
from datetime import timedelta
from io import BytesIO
from threading import Event
from uuid import uuid4

import pytest

from applications.homeassistant import parse_homeassistant_options
from applications.homeassistant.composition import _compose_homeassistant
from core.configuration import ConfigurationError
from infrastructure.homeassistant import HomeAssistantError, HomeAssistantRequestRejectedError
from infrastructure.notifications.homeassistant import HomeAssistantDailyDiscountDigestChannel
from infrastructure.smart_alerts import MobilePush, SmartAlerts
from infrastructure.smart_alerts import mobile
from tests.integration.test_smart_alerts import baseline, setup_alerts, snap, LIMIT, NOW, URL
from tests.unit.homeassistant.test_notification_channel import RecordingClient
from tests.unit.homeassistant_app.helpers import create_options
from tests.unit.homeassistant_app.test_catalog_composition import _TextClient

PHONE = "notify.mobile_app_phone"


def event(action):
    return {"event_type": "mobile_app_notification_action", "data": {"action": action}}


@pytest.mark.parametrize("invalid", [PHONE, ["notify.all"], [PHONE, PHONE], [None], ["notify.mobile_app_x/other"]])
def test_invalid_services(tmp_path, invalid):
    with pytest.raises(ConfigurationError):
        parse_homeassistant_options(create_options(mobile_notify_services=invalid), tmp_path)


def test_composed_dual_delivery_and_restart(tmp_path):
    options = create_options(catalog_enabled=True, product_urls=[], smart_alerts_enabled=True,
                             mobile_notify_services=[PHONE], individual_notifications_enabled=False,
                             target_prices=[{"url":URL,"amount":"999.90"}])
    config = parse_homeassistant_options(options, tmp_path)
    for i in range(2):
        app = _compose_homeassistant(config, "token", lambda: NOW + timedelta(minutes=i), uuid4)
        sync = app.catalog_workflow._batch_synchronizer
        sync._http_client = _TextClient()
        client = RecordingClient()
        sync._smart_alerts.channel._client = app.mobile.client = client
        app.catalog_workflow.run((), NOW + timedelta(minutes=i), False)
        assert [c[1] for c in client.calls] == (["mobile_app_phone", "send_message"] if not i else [])


def prepare(tmp_path):
    store, dashboard, mail, _ = setup_alerts(tmp_path, "60")
    phone = RecordingClient()
    channel = HomeAssistantDailyDiscountDigestChannel(mail, "notify.test")
    push = MobilePush(phone, (PHONE,"notify.mobile_app_tablet"), dashboard, lambda: NOW)
    dispatch = SmartAlerts(dashboard.path, dashboard, channel, LIMIT, push)
    baseline(store)
    item = snap(60)
    store.save(item)
    return dispatch, phone, mail, item


def test_choice_is_bound_to_sku_and_single_use(tmp_path):
    dispatch, phone, mail, item = prepare(tmp_path)
    dispatch.process((item,), NOW)
    assert len(phone.calls) == 2 and len(mail.calls) == 1
    domain, service, payload = phone.calls[0]
    assert (domain, service) == ("notify", "mobile_app_phone")
    assert "100/100" in payload["message"]
    assert "cíl 60 CZK" in payload["message"]
    assert "Cílová cena dosažena i mimořádná sleva" in payload["title"]
    buy, watch, hide = payload["data"]["actions"]
    assert buy == {"action":"URI","title":"Koupit","uri":URL}
    assert [watch["title"],hide["title"]] == ["Sledovat","Skrýt"]
    push = MobilePush(phone, (PHONE,), dispatch.source, lambda: NOW)
    for invalid in [None, {}, event("PW_F_"+"a"*32), event("OTHER"), {"event_type":mobile._EVENT}]:
        push.handle(invalid)
    assert not dispatch.source.file.exists()
    push.handle(event(watch["action"]))
    push.handle(event(hide["action"]))
    row = dispatch.source.catalog(NOW)["items"][0]
    assert row["favorite"] and not row["hidden"] and row["target"] == "60"


def test_expiration_and_bad_ledger(tmp_path):
    dispatch, phone, mail, item = prepare(tmp_path)
    dispatch.process((item,), NOW)
    push = dispatch.mobile
    push.clock = lambda: NOW + timedelta(days=1)
    push.handle(event(phone.calls[0][2]["data"]["actions"][-1]["action"]))
    assert not push.dashboard.file.exists()
    push.file.write_text("[]")
    with pytest.raises(ValueError):
        push.handle(event("PW_H_"+"0"*32))


def test_independent_rejection_and_no_repeat(tmp_path):
    dispatch, phone, mail, item = prepare(tmp_path)
    phone.failure = HomeAssistantError("timeout")
    mail.failure = HomeAssistantRequestRejectedError("rejected")
    dispatch.process((item,), NOW)
    phone.failure = mail.failure = None
    dispatch.process((item,), NOW)
    assert len(phone.calls) == 2 and len(mail.calls) == 2


def test_mobile_failure_does_not_stop_mail(tmp_path):
    dispatch, phone, mail, item = prepare(tmp_path)
    (tmp_path/"mobile-alerts.json").write_text("[]")
    dispatch.process((item,), NOW)
    assert not phone.calls and len(mail.calls) == 1


def test_untrusted_link_omitted(tmp_path):
    from dataclasses import replace
    from core.notifications import DailyDiscountDigest
    dispatch, phone, mail, item = prepare(tmp_path)
    item = replace(item, product=replace(item.product, url="https://lidl.cz.evil.example/p/x/p123"))
    history = dispatch.history.assess((item,), NOW)
    digest = DailyDiscountDigest(NOW.date(), NOW, (item.product,), "Test", price_assessments=history)
    dispatch.mobile.send_alert(digest, "Test")
    assert all(a["action"] != "URI" for a in phone.calls[0][2]["data"]["actions"])


def test_stream_and_hide(tmp_path, monkeypatch):
    dispatch, phone, mail, item = prepare(tmp_path)
    dispatch.process((item,), NOW)
    choice = phone.calls[0][2]["data"]["actions"][-1]["action"]
    body = b'data: ping\n\ndata: ping\n\ndata: ' + json.dumps(event(choice)).encode() + b'\n\n'
    connected = Event()
    def stream(req, timeout):
        assert req.full_url.endswith("/stream?restrict=mobile_app_notification_action")
        assert req.get_header("Authorization") == "Bearer test"
        return BytesIO(body)
    monkeypatch.setattr(mobile, "urlopen", stream)
    original = dispatch.mobile.handle
    def callback(value):
        original(value)
        connected.set()
    monkeypatch.setattr(dispatch.mobile, "handle", callback)
    with dispatch.mobile.listen("test"):
        assert connected.wait(3)
    assert dispatch.source.catalog(NOW)["items"][0]["hidden"]


def test_disconnect_and_stop(tmp_path, monkeypatch):
    push = prepare(tmp_path)[0].mobile
    stop = Event()
    def stream(req, timeout):
        stop.set()
        return BytesIO(b"data: ping\n")
    monkeypatch.setattr(mobile, "urlopen", stream)
    push._listen("test", stop)
    stop.clear()
    def failure(req, timeout):
        stop.set()
        raise OSError
    monkeypatch.setattr(mobile, "urlopen", failure)
    push._listen("test", stop)
