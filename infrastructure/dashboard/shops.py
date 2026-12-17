"""Fixed Czech shop sources and an independent price cache."""

import json
import logging
import re
from datetime import datetime, timedelta
from html import unescape

from infrastructure.dashboard.care import _write
from infrastructure.http import HttpClientError

_HOME = "https://www.hometrio.cz"
_LIST = _HOME + "/naradi-a-dilna/m-parkside"
_PAGES = (_LIST, _LIST + "/pg-2")
_HEAD = re.compile(r'<h4\b[^>]*>\s*<a href="(/p/[\w-]+)"[^>]*>([^<]+)</a>', re.I)
_STOCK = re.compile(r'class="availability [^"]*"[^>]*>\s*(Skladem|Není skladem)\s*<', re.I)
_PRICE = re.compile(r'<strong class="[^"]*\bprice-main\b[^"]*">\s*(\d[\d\s]*(?:,\d{1,2})?)\s*Kč\s*</strong>')
_ERRORS = (ValueError, KeyError, TypeError, OSError, AttributeError)
_SOURCES = {
    "hometrio": ("Hometrio", _HOME, "shop-prices.json"),
    "risesnu": ("Říše snů", "https://www.risesnu.cz", "shop-risesnu.json"),
    "nejlevnejsizbozi": ("Nejlevnější Zboží", "https://www.nejlevnejsizbozi.cz", "shop-nejlevnejsizbozi.json"),
}
_PATH = r"/(?:[a-zA-Z0-9_-]+/){1,5}"
_CONDITION = re.compile(r"rozbalen|použit|vystaven|poškozen|repasovan|bazar|nefunkční|zánovní", re.I)


def _brand_page(html, key):
    shop, origin, _ = _SOURCES[key]
    offers = {}
    for card in html.split('data-micro="product"')[1:]:
        link = re.search(r'<a\b[^>]*href="(' + _PATH + r')"[^>]*data-micro="url"', card)
        name = re.search(r'<span data-micro="name"[^>]*>\s*([^<]+)</span>', card)
        offer = re.search(r'<div data-micro="offer"[^>]*>', card)
        if not (link and name and offer) or _CONDITION.search(unescape(card[:offer.end()])):
            continue
        title = " ".join(unescape(name[1]).split())
        attrs = dict(re.findall(r'data-micro-([\w-]+)="([^"]*)"', offer[0]))
        price = attrs.get("price", "")
        stock = attrs.get("availability")
        if (not title.lower().startswith("parkside ") or attrs.get("price-currency") != "CZK"
                or not re.fullmatch(r"\d{1,7}(?:\.\d{1,2})?", price) or float(price) <= 0
                or stock not in ("https://schema.org/InStock", "https://schema.org/OutOfStock")):
            continue
        offers[link[1]] = dict(shop=shop, name=title, url=origin + link[1], price=price,
                               available=stock == "https://schema.org/InStock")
    if not offers:
        raise ValueError("No verifiable brand offers")
    return offers


def _listings(html):
    offers = {}
    for card in re.findall(r"<article\b[^>]*>.*?</article>", html, re.S):
        head = _HEAD.search(card)
        price = _PRICE.search(unescape(card))
        stock = _STOCK.search(card)
        if not (head and price and stock and "parkside" in head[2].lower()):
            continue
        amount = "".join(price[1].split()).replace(",", ".")
        if not 0 < float(amount) < 10000000:
            continue
        name = " ".join(unescape(head[2]).split())
        offers[head[1]] = dict(shop="Hometrio", name=name, url=_HOME + head[1],
                              price=amount, available=stock[1].lower() == "skladem")
    if not offers:
        raise ValueError("No verifiable shop offers")
    return offers


def _load(file, key="hometrio"):
    shop, origin, _ = _SOURCES[key]
    pattern = re.escape(origin) + (r"/p/[\w-]+" if key == "hometrio" else _PATH)
    try:
        data = json.loads(file.read_text("utf8"))
        if (datetime.fromisoformat(data["attempt"]).tzinfo and
                (data["checked"] is None or datetime.fromisoformat(data["checked"]).tzinfo)
                and isinstance(data["offers"], list) and all(
                    isinstance(o["name"], str) and o["shop"] == shop and type(o["available"]) is bool
                    and re.fullmatch(pattern, o["url"])
                    and re.fullmatch(r"\d{1,7}(?:\.\d{1,2})?", o["price"])
                    and float(o["price"]) > 0 for o in data["offers"])):
            return data
    except _ERRORS:
        pass
    return dict(attempt=None, checked=None, offers=[])


def _refresh_stores(path, client, now):
    for key in _SOURCES:
        _refresh_one(path, client, now, key)


def _refresh_one(path, client, now, key):
    shop, origin, filename = _SOURCES[key]
    file = path.with_name(filename)
    data = _load(file, key)
    interval = 6 if data["checked"] == data["attempt"] else 1
    if data["attempt"] and timedelta(0) <= now - datetime.fromisoformat(data["attempt"]) < timedelta(hours=interval):
        return
    data["attempt"] = now.isoformat()
    try:
        offers = {}
        if key == "hometrio":
            for page in _PAGES:
                offers.update(_listings(client.get(page)))
        else:
            offers = _brand_page(client.get(origin + "/znacka/parkside/"), key)
        data.update(checked=now.isoformat(), offers=list(offers.values()))
    except (*_ERRORS, HttpClientError):
        logging.warning("%s comparison unavailable, retaining prior check", shop)
    try:
        _write(file, data)
    except OSError:
        logging.warning("Shop price cache unavailable")


def _store_data(path, now):
    offers, sources = [], {}
    for key, (shop, _, filename) in _SOURCES.items():
        rows, state = _snapshot(_load(path.with_name(filename), key), now)
        sources[key] = dict(shop=shop, **state)
        offers.extend(dict(row, source=key, checked=state["checked"], status=state["status"]) for row in rows)
    times = [s["checked"] for s in sources.values() if s["count"]]
    status = "ok" if any(s["status"] == "ok" for s in sources.values()) else "cached" if times else "unavailable"
    return offers, dict(sources=sources, count=len(offers), checked=max(times, default=None), status=status)


def _snapshot(data, now):
    checked = data["checked"]
    if not checked or not timedelta(0) <= now - datetime.fromisoformat(checked) < timedelta(days=1):
        return [], dict(status="unavailable", checked=checked, count=0)
    return data["offers"], dict(status="ok" if checked == data["attempt"] else "cached",
                                checked=checked, count=len(data["offers"]))
