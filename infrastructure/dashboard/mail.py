"""Read-only receipt intake. No raw messages, sender headers or credentials in drafts."""

import hashlib
import imaplib
import json
import re
import ssl
from datetime import timedelta
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser

from infrastructure.dashboard.care import _write
from infrastructure.dashboard.receipts import _scan


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines = []
        self.ignore = False

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "head"):
            self.ignore = True
        if tag in ("br", "p", "div", "tr", "li", "h1", "h2"):
            self.lines.append("\n")

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head"):
            self.ignore = False
        if tag in ("p", "tr", "div", "li"):
            self.lines.append("\n")

    def handle_data(self, data):
        if not self.ignore:
            self.lines.append(" ".join(data.split()) + " ")


def _decode(raw):
    message = BytesParser(policy=policy.default).parsebytes(raw)
    texts = []
    for part in message.walk():
        if part.get_content_type() == "application/pdf":
            payload = part.get_payload(decode=True)
            if payload and payload.startswith(b"%PDF-") and len(payload) <= 3600004:
                try:
                    texts.append(_scan(payload)["text"])
                except ValueError:
                    continue
                if len(texts) == 5:
                    break
    if not texts:
        part = message.get_body(preferencelist=("plain", "html"))
        if part is not None:
            value = part.get_content()
            if part.get_content_type() == "text/html":
                parser = _Text()
                parser.feed(value)
                value = "".join(parser.lines)
            texts.append(value)
    return list(dict.fromkeys(t.strip()[:30000] for t in texts
                              if re.search(r"\d+[.,]\d\d\b", t)))[:5]


def _ok(reply):
    status, data = reply
    if status != "OK":
        raise ValueError
    return data


def _fetch(settings, now):
    host, user, secret, folder = settings
    if not (user and secret and re.fullmatch(r"[a-zA-Z0-9._-]{1,100}", folder)
            and folder.lower() != "inbox" and re.fullmatch(r"[a-zA-Z0-9.-]+", host)):
        raise ValueError
    since = (now - timedelta(days=30)).strftime("%d-%b-%Y")
    with imaplib.IMAP4_SSL(host, 993, ssl_context=ssl.create_default_context(), timeout=12) as client:
        _ok(client.login(user, secret))
        _ok(client.select(folder, readonly=True))
        epoch = client.response("UIDVALIDITY")[1][0].decode()
        ids = _ok(client.uid("SEARCH", None, "SINCE", since))[0].split()
        for uid in reversed(ids[-5000:]):
            key = hashlib.sha256(json.dumps([host, user, folder, epoch, int(uid)]).encode()).hexdigest()
            yield key, client, uid


def _read(client, uid):
    data = _ok(client.uid("FETCH", uid, "(BODY.PEEK[]<0.5242881>)"))
    if not isinstance(data[0], tuple) or len(data[0][1]) > 5242880:
        return []
    return _decode(data[0][1])


def _poll(shop, now):
    if not shop.mail_settings:
        return "off"
    try:
        with shop.lock:
            state = shop._load()
            seen = set(state.get("mailSeen", []))
            remaining = 20 - len(state.get("inbox", {}))
        updates = {}
        skipped = False
        for key, client, uid in _fetch(shop.mail_settings, now):
            if key in seen:
                continue
            if remaining < 5 or len(updates) >= 3:
                break
            try:
                texts = _read(client, uid)
            except (ValueError, LookupError, RecursionError):
                texts = []
            skipped |= not texts
            updates[key] = texts
            remaining -= len(texts)
        with shop.lock:
            state = shop._load()
            inbox = state.setdefault("inbox", {})
            for key, texts in updates.items():
                for text in texts:
                    draft = hashlib.sha256(text.encode()).hexdigest()
                    if draft not in state.get("mailDone", []):
                        inbox.setdefault(draft, text)
            if updates:
                state["mailSeen"] = (state.get("mailSeen", []) + list(updates))[-5000:]
                _write(shop.file, state)
        return "full" if len(inbox) > 15 else "skipped" if skipped else "ok"
    except Exception:
        # IMAP exceptions can include server responses and private account information.
        return "error"
