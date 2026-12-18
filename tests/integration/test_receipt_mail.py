"""Mailbox intake does not change remote mail or write unconfirmed expenses."""

from email.message import EmailMessage
from unittest.mock import MagicMock

import pytest

from applications.homeassistant.configuration import parse_homeassistant_options
from applications.homeassistant.main import _configure_mail
from infrastructure.dashboard import mail
from infrastructure.persistence.migration._format import canonical_options
from tests.integration.test_smart_alerts import NOW, setup_alerts
from tests.unit.homeassistant_app.helpers import create_options


def test_mime(monkeypatch):
    msg = EmailMessage()
    msg.set_content("<head><style>test</style></head><div>Lidl</div><table><tr><td>Pila</td>"
                    "<td>99,00</td></tr></table><script>hidden</script><br>Celkem 99,00", subtype="html")
    html, = mail._decode(msg.as_bytes())
    assert "Pila 99,00" in html and "hidden" not in html and "test" not in html
    assert not mail._decode(b"Content-Type: image/png\r\n\r\nimage")
    msg.add_attachment(b"bad", maintype="application", subtype="pdf")
    msg.add_attachment(b"%PDF-0", maintype="application", subtype="pdf")

    def scan(payload):
        if payload == b"%PDF-0":
            raise ValueError
        return {"text": "Vrtačka 80,00"}

    monkeypatch.setattr(mail, "_scan", scan)
    assert mail._decode(msg.as_bytes()) == [html]
    for _ in range(6):
        msg.add_attachment(b"%PDF-1", maintype="application", subtype="pdf")
    assert mail._decode(msg.as_bytes()) == ["Vrtačka 80,00"]


def test_mailbox(tmp_path, monkeypatch):
    _, app, _, _ = setup_alerts(tmp_path)
    shop = app.shopping
    conn = MagicMock()
    factory = MagicMock()
    factory.return_value.__enter__.return_value = conn
    monkeypatch.setattr(mail.imaplib, "IMAP4_SSL", factory)
    assert mail._poll(shop, NOW) == "off"
    factory.assert_not_called()
    options = create_options(catalog_enabled=True, product_urls=[], receipt_imap_user="a@example.org",
                             receipt_imap_secret="secret")
    parse_homeassistant_options(options, tmp_path)
    assert b"secret" not in canonical_options(options)
    _configure_mail(MagicMock(dashboard=app), options)
    assert shop.mail_settings == ("imap.gmail.com", "a@example.org", "secret", "PriceWatch")
    conn.login.return_value = ("NO", [])
    assert mail._poll(shop, NOW) == "error"
    conn.login.return_value = conn.select.return_value = ("OK", [])
    conn.response.return_value = ("UIDVALIDITY", [b"123"])
    messages = {b"1": b"Lidl\nBit 20,00", b"2": b"other", b"3": b"Lidl\nPila 90,00",
                b"4": b"Lidl\nPila 90,00"}
    fetched = []

    def uid(action, key, *args):
        if action == "SEARCH":
            return "OK", [b" ".join(messages)]
        assert action == "FETCH" and "BODY.PEEK" in args[0]
        fetched.append(key)
        return "OK", [(b"header", messages[key])]

    conn.uid.side_effect = uid
    assert mail._poll(shop, NOW) == "skipped"
    conn.select.assert_called_with("PriceWatch", readonly=True)
    state = shop.view(NOW)
    assert len(state["inbox"]) == 1 and not state["entries"]
    assert "secret" not in shop.file.read_text()
    draft = next(iter(state["inbox"]))
    cmd = dict(action="receipt", id="scan", draft=draft, revision=0, day=state["today"],
               shop="Lidl", rows=[dict(id="", name="Pila", qty=1, paid="90")], total="90")
    with pytest.raises(ValueError):
        shop.view(NOW, dict(cmd, total="99"))
    assert draft in shop.view(NOW)["inbox"]
    assert not shop.view(NOW, cmd)["inbox"]
    messages[b"5"] = messages[b"4"]
    assert mail._poll(shop, NOW) == "ok"
    assert fetched == [b"4", b"3", b"2", b"5", b"1"]
    key, = shop.view(NOW)["inbox"]
    assert not shop.view(NOW, dict(action="dismissMail", id=key, revision=1))["inbox"]
    with pytest.raises(ValueError):
        shop.view(NOW, dict(action="dismissMail", id=key, revision=2))
    assert mail._poll(shop, NOW) == "ok"
    assert len(shop.view(NOW)["entries"]) == 1
    assert len(fetched) == 5
    messages[b"6"] = b"x"*5242881
    assert mail._poll(shop, NOW) == "skipped"
    messages[b"7"] = b"Content-Type: text/plain; charset=bad-charset\n\nBad 90,00"
    assert mail._poll(shop, NOW) == "skipped"
    shop.mail_settings = ("host", "user", "secret", "INBOX")
    assert mail._poll(shop, NOW) == "error"
