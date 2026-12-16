"""Read dated Lidl campaigns without inserting prospective prices into history."""

import json
import logging
import re
from datetime import datetime, timedelta
from html import unescape
from urllib.parse import urljoin

from infrastructure.dashboard.care import _write
from infrastructure.http import HttpClientError
from infrastructure.providers.lidl import LidlParksideCatalog

_HOME = "https://www.lidl.cz/"
_DATE = re.compile(r"\bod\s+(\d{1,2})\.\s*(\d{1,2})\.", re.I)
_LINK = re.compile(r'(?:^|\s)(headline|subheadline|href)="([^"]+)"')
_ERRORS = (ValueError, TypeError, KeyError, OverflowError, OSError, AttributeError)


def _campaigns(html, today):
    links = {}
    for tag in re.findall(r'<[^<>]*\bsubheadline="[^<>]*>', html):
        fields = dict(_LINK.findall(tag))
        date = _DATE.search(fields.get("subheadline", ""))
        url = urljoin(_HOME, fields.get("href", ""))
        if not date or not re.fullmatch(r"https://www\.lidl\.cz/c/[\w/-]+/[as]\d+", url):
            continue
        day, month = map(int, date.groups())
        for offset in range(1, 32):
            start = today + timedelta(days=offset)
            if (start.day, start.month) == (day, month):
                links[url] = (not re.search("parkside|díln|garáž", fields.get("headline", ""), re.I), start)
                break
    return sorted(links, key=links.get)


def _offers(html, today, zone):
    for raw in re.findall(r'\bdata-grid-data="([^"]+)"', html):
        try:
            item = json.loads(unescape(raw))
            name = item["fullTitle"].strip()
            url = urljoin(_HOME, item["canonicalUrl"])
            if not name.upper().startswith("PARKSIDE") or not re.fullmatch(
                    r"https://www\.lidl\.cz/p/[\w-]+/p\d+", url):
                continue
            start = datetime.fromtimestamp(item["storeStartDate"], zone).date()
            end = datetime.fromtimestamp(item["storeEndDate"], zone).date()
            if not today < start <= today + timedelta(days=31) or end < start:
                continue
            image = item.get("image")
            if not re.fullmatch(r"https://www\.lidl\.cz/assets/[\w./-]+", str(image)):
                image = None
            price = item.get("price") or {}
            amount = price.get("price")
            scheduled = None
            if (price.get("currencyCode") == "CZK" and type(amount) in (float, int)
                    and 0 < amount < 10000000 and price.get("variantsHaveDifferentPrices") is False
                    and price.get("startDate")):
                date = datetime.fromisoformat(price["startDate"])
                if date.tzinfo and date.astimezone(zone).date() == start:
                    scheduled = amount
            yield dict(name=name[:180], url=url, image=image, start=start.isoformat(),
                       end=end.isoformat(), campaign=item.get("listName") or "Lidl", online=scheduled)
        except _ERRORS:
            continue


def _scan(client, now, zone):
    today = now.astimezone(zone).date()
    home = client.get(_HOME)
    if "subheadline=" not in home:
        raise ValueError("unrecognized campaign page")
    links = _campaigns(home, today)
    events = {}
    for url in links[:10]:
        page = client.get(url)
        for offer in _offers(page, today, zone):
            events[offer["start"], LidlParksideCatalog.page_key(offer["url"])] = offer
    return dict(checked=now.isoformat(), events=list(events.values()), truncated=len(links) > 10)


def _cached(path):
    try:
        data = json.loads(path.read_text("utf8"))
        if (isinstance(data["events"], list) and datetime.fromisoformat(data["checked"]).tzinfo
                and ("retry" not in data or datetime.fromisoformat(data["retry"]).tzinfo)
                and all(isinstance(e, dict) and {"url","start","end","image","name"} <= e.keys()
                        for e in data["events"])):
            return data
    except _ERRORS:
        pass
    return {}


def _refresh(app, now):
    file = app.path.with_name("campaigns.json")
    data = _cached(file)
    deadline = data.get("retry", data.get("checked"))
    if deadline and now < datetime.fromisoformat(deadline) + timedelta(hours=1 if "retry" in data else 6):
        return
    try:
        data = _scan(app.campaign_client, now, app.zone)
    except (*_ERRORS, HttpClientError):
        logging.warning("Campaign update failed")
        data.setdefault("events", [])
        data.setdefault("checked", (now - timedelta(days=2)).isoformat())
        data["retry"] = now.isoformat()
    try:
        _write(file, data)
    except OSError:
        logging.warning("Campaign cache unavailable")


def _calendar(app, now, hidden):
    data = _cached(app.path.with_name("campaigns.json"))
    today = now.astimezone(app.zone).date().isoformat()
    if not data or now - datetime.fromisoformat(data["checked"]) >= timedelta(days=1):
        return dict(events=[], status="unavailable")
    rows = [r for r in data["events"] if r["start"] > today and LidlParksideCatalog.page_key(r["url"]) not in hidden]
    return dict(events=sorted(rows, key=lambda r: (r["start"], r["name"])),
                checked=data["checked"], status="cached" if "retry" in data else "partial" if data["truncated"] else "ok")


def _new_pages(db, now):
    rows = db.execute("SELECT external_id, first_seen_at FROM catalog_entries WHERE provider_id=?",
                      (str(LidlParksideCatalog.id.value),)).fetchall()
    seen = {key: datetime.fromisoformat(at) for key, at in rows}
    initial = min(seen.values(), default=now)
    return {key: at.isoformat() for key, at in seen.items()
            if at != initial and timedelta(0) <= now - at < timedelta(days=7)}
