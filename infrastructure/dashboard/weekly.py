"""Sunday shopping digest and isolated weekly jobs for the catalog writer."""

import json
import logging
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from decimal import Decimal
from html import escape

from core.shopping import compare_prices, monthly_totals, personal_picks
from core.state import StateStoreError
from core.watch import DigestWatchPolicy
from infrastructure.dashboard.care import _maintain, _write
from infrastructure.dashboard.events import _calendar, _new_pages
from infrastructure.providers.lidl import LidlParksideCatalog
from infrastructure.homeassistant import HomeAssistantError
from infrastructure.notifications.homeassistant.html_digest import _DASHBOARD, _url

_ERRORS = (OSError, sqlite3.Error, ValueError, TypeError, KeyError, StateStoreError, ArithmeticError)


def _rows(db, s):
    currency = s.product.currency.value
    for raw, in db.execute("SELECT snapshot FROM observations WHERE product_id=? ORDER BY sequence",
                           (str(s.product.id.value),)):
        data = json.loads(raw)
        product = data["product"]
        price = product["current_price"]
        at = datetime.fromisoformat(data["timestamp"])
        if price["currency"] == currency and at <= s.timestamp:
            yield at, Decimal(price["amount"]), product["availability"]


def _tile(line, image, name):
    photo = _url(image, photo=True)
    if not photo:
        return f'<p style="border-bottom:1px solid #dae7e4;padding:8px">{line}</p>'
    return (f'<table role="presentation" width="100%" style="border-bottom:1px solid #dae7e4">'
            f'<tr><td width="90" style="padding:8px"><img width="80" src="{photo}" '
            f'alt="{name}" style="display:block;width:80px;height:auto"></td>'
            f'<td style="padding:8px">{line}</td></tr></table>')


def _report(app, now):
    current = app.reader.latest_snapshots()
    policy = DigestWatchPolicy(app.resolve(current))
    start = now - timedelta(days=7)
    groups = {name: [] for name in ("TOP 10 podle úspory proti 90 dnům", "Největší poklesy za týden",
                                     "Historická minima", "Znovu dostupné", "Vývoj oblíbených")}
    top, drops, lows, returns, favorites = groups.values()
    hidden, news = set(), []
    ledger = app.shopping.view(now)
    selection = personal_picks(current, policy, ledger, now)
    suggested = []
    with closing(sqlite3.connect(app.path.as_uri() + "?mode=ro", uri=True)) as db:
        recent = _new_pages(db, now)
        for s in current:
            p = s.product
            rule = policy.preference(p)
            page = LidlParksideCatalog.page_key(p.url)
            if rule and rule.hidden:
                hidden.add(page)
            included = policy.preferences.included_categories
            if ((rule and rule.hidden) or p.currency.value != "CZK"
                    or not timedelta(0) <= now - s.timestamp <= timedelta(days=1)
                    or (included and not policy.is_watched(p) and not set(policy.categories(p)).intersection(included))):
                continue
            info = compare_prices(list(_rows(db, s)), app.zone)
            price = p.current_price.amount
            saving = info["windows"][-1]["saving"]
            name = escape(p.name[:100])
            url = _url(p.url)
            link = f'<a style="color:#135944" href="{url}">{name}</a>' if url else name
            line = f"{link} · <b>{price} Kč</b>"
            key = str(p.id.value)
            if selection["personal"] and key in selection["picks"]:
                reason = selection["picks"][key]
                suggested.append((-list(selection["picks"]).index(key), line + " · " + escape(reason), p.image_url, name))
            if page in recent:
                news.append((recent[page], line + (" · nedostupné" if not p.availability else ""), p.image_url, name))
            delta = info["drop"]
            if rule and rule.favorite:
                trend = f"{-delta:+.2f} Kč" if p.availability else "nedostupné"
                favorites.append((delta, line + " · " + trend, p.image_url, name))
            if not p.availability:
                continue
            if saving and saving > 0:
                advice = "Koupit" if saving >= 15 else "Počkat na větší pokles"
                top.append((saving, f"{line} · {saving} % pod mediánem · {advice}", p.image_url, name))
            if delta > 0:
                drops.append((delta, f"{line} · pokles o {delta} Kč", p.image_url, name))
            if info["record"] and info["record"] >= start and price == info["minimum"]:
                lows.append((delta, line, p.image_url, name))
            if info["returned"] and info["returned"] >= start:
                returns.append((info["returned"], line + f" · po {info['minutes'] // 60} h", p.image_url, name))
    if suggested:
        groups["Pro vás podle nákupů"] = suggested
    if news:
        groups["Novinky za 7 dní"] = news
    upcoming = []
    for event in _calendar(app, now, hidden)["events"]:
        date = datetime.fromisoformat(event["start"])
        end = datetime.fromisoformat(event["end"])
        name = escape(event["name"][:100])
        link = f'<a style="color:#135944" href="{_url(event["url"])}">{name}</a>'
        if event.get("online"):
            link += f' · e-shop od {date:%d.%m.} za {event["online"]} Kč'
        upcoming.append((-date.toordinal(), f"{link} · {date:%d.%m.} – {end:%d.%m.%Y}", event["image"], name))
    if upcoming:
        groups["Chystá se v prodejnách"] = upcoming
    today = now.astimezone(app.zone).date()
    entries = [e for e in ledger["entries"]
               if (today - timedelta(days=6)).isoformat() <= e["day"] <= today.isoformat()]
    totals = monthly_totals(entries, None)
    saved = totals["savings"]
    summary = f"Útrata {totals['spent']} Kč · " + (
        f"úspora {saved} Kč u {totals['covered']} porovnatelných nákupů" if saved else "bez srovnatelných nákupů")
    parts = [f'<div style="font:16px/1.5 Arial;color:#183748;max-width:660px;margin:auto">'
             f'<h1>Price Watch · {today:%d.%m.%Y}</h1><p>Posledních 7 dní · {summary}</p>']
    for title, items in groups.items():
        parts.append(f'<h2 style="color:#135944">{title}</h2>')
        for _, line, image, name in sorted(items, key=lambda x: x[0], reverse=True)[:10]:
            parts.append(_tile(line, image, name))
        if not items:
            parts.append("<p>Žádné odpovídající položky.</p>")
    parts.append(f'<p>Porovnáváme dostupné ceny stejné varianty v Kč. Doporučení koupit platí při úspoře '
                 f'alespoň 15 % proti mediánu. V každé části je nejvýše 10 položek.</p>'
                 f'<a href="{escape(app.dashboard_url or _DASHBOARD)}">Otevřít Price Watch</a></div>')
    return summary, "".join(parts)


def _weekly(app, now, client, entity):
    local = now.astimezone(app.zone)
    if not entity or local.weekday() != 6 or local.hour < 8:
        return "waiting"
    day = local.date().isoformat()
    file = app.path.with_name("weekly-shopping.json")
    previous = json.loads(file.read_text("utf8")) if file.exists() else {}
    if previous.get("day") == day:
        return previous["status"]
    summary, html = _report(app, now)
    _write(file, dict(day=day, status="uncertain"))
    try:
        client.call_service("smtp", "send_message", dict(entity_id=entity,
            title=f"Price Watch · Týdenní nákupní přehled {local:%d.%m.%Y}",
            message=summary + "\n" + (app.dashboard_url or _DASHBOARD), html=html))
    except HomeAssistantError:
        return "uncertain"
    _write(file, dict(day=day, status="accepted"))
    return "accepted"


def _scheduled(app, now, client, entity):
    stats = app.diagnostics.stats
    try:
        stats["weekly"] = _weekly(app, now, client, entity)
    except _ERRORS:
        logging.exception("Weekly shopping report unavailable")
        stats["weekly"] = "error"
    try:
        stats["care"] = _maintain(app.path, now)
    except _ERRORS:
        logging.exception("Database care failed")
        stats["care"] = {"status": "error"}
