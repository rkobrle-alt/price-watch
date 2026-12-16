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


def _load(file):
    try:
        data = json.loads(file.read_text("utf8"))
        if (datetime.fromisoformat(data["attempt"]).tzinfo and
                (data["checked"] is None or datetime.fromisoformat(data["checked"]).tzinfo)
                and isinstance(data["offers"], list) and all(
                    isinstance(o["name"], str) and o["shop"] == "Hometrio" and type(o["available"]) is bool
                    and re.fullmatch(r"https://www\.hometrio\.cz/p/[\w-]+", o["url"])
                    and re.fullmatch(r"\d{1,7}(?:\.\d{1,2})?", o["price"]) for o in data["offers"])):
            return data
    except _ERRORS:
        pass
    return dict(attempt=None, checked=None, offers=[])


def _refresh_stores(path, client, now):
    file = path.with_name("shop-prices.json")
    data = _load(file)
    interval = 6 if data["checked"] == data["attempt"] else 1
    if data["attempt"] and timedelta(0) <= now - datetime.fromisoformat(data["attempt"]) < timedelta(hours=interval):
        return
    data["attempt"] = now.isoformat()
    try:
        offers = {}
        for page in _PAGES:
            offers.update(_listings(client.get(page)))
        data.update(checked=now.isoformat(), offers=list(offers.values()))
    except (*_ERRORS, HttpClientError):
        logging.warning("Hometrio comparison unavailable, retaining prior check")
    try:
        _write(file, data)
    except OSError:
        logging.warning("Shop price cache unavailable")


def _store_data(path, now):
    data = _load(path.with_name("shop-prices.json"))
    checked = data["checked"]
    if not checked or not timedelta(0) <= now - datetime.fromisoformat(checked) < timedelta(days=1):
        return [], dict(status="unavailable", checked=checked, count=0)
    return data["offers"], dict(status="ok" if checked == data["attempt"] else "cached",
                                checked=checked, count=len(data["offers"]))
