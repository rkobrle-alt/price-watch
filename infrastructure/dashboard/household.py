"""Read-only inventory and household aggregates built from the shopping ledger."""

import json
import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from html import escape
from unicodedata import normalize

from core.watch import DigestWatchPolicy
from infrastructure.dashboard.care import _write
from infrastructure.dashboard.weekly import _ERRORS, _DASHBOARD
from infrastructure.homeassistant import HomeAssistantError


def _spec(name):
    t = normalize("NFKD", name.lower()).encode("ascii", "ignore").decode()
    small = re.search(r"\bx\s*12\s*v\s*team\b|\b(?:papk|plgk)\s*12", t)
    large = re.search(r"\bx\s*20\s*v\s*team\b|\b(?:paps?|plgs?|pdslg)\s*20", t)
    family = "?" if bool(small) == bool(large) else "12" if small else "20"
    kind = "tool"
    if not re.search(r"\b(?:sada|set|s|pro|bez)\b|\+", t):
        if re.search(r"\b(?:rychlo)?nabijecka\b", t):
            kind = "charger"
        elif re.search(r"\bakumulator\b", t):
            kind = "battery"
    tool = re.search(r"\b(?:aku|vrtack|sroubovak|brusk|pila\b|kladivo|utahovak|sekack|vysavac|kleste|kompresor|svareck|meridlo|multimetr|frezk|rezack|hobl[ií]k|cerpadlo|pajeck)", t)
    return family, kind, bool(tool or kind != "tool")


def _project(state, today):
    gear = {}
    for e in state["entries"]:
        family, kind, tool = _spec(e["name"])
        e.setdefault("asset", tool)
        e.setdefault("kind", kind)
        e.setdefault("family", state.get("systems", {}).get(e["id"], family))
        e.setdefault("category", {"tool": "Nářadí", "battery": "Baterie", "charger": "Nabíječky"}[e["kind"]]
                     if e["asset"] else "Ostatní")
        e["due"] = bool(e.get("until") and today <= date.fromisoformat(e["until"]) <= today + timedelta(days=30))
        if e["asset"]:
            gear[e["key"]] = e
    manual = state.get("gear", {})
    state["equipment"] = {**{k: e for k, e in gear.items() if e["id"] not in manual}, **manual}
    state["value"] = str(sum((Decimal(e["paid"]) for e in gear.values()), Decimal(0)))


def _deals(app, now, ledger):
    families = {g["family"] for g in ledger["equipment"].values()} - {"?"}
    if not families:
        return 0
    snapshots = app.reader.latest_snapshots()
    policy = DigestWatchPolicy(app.resolve(snapshots))
    count = 0
    for s in snapshots:
        p = s.product
        family, kind, _ = _spec(p.name)
        family = ledger.get("systems", {}).get(str(p.id.value), family)
        pref = policy.preference(p)
        if (family in families and kind != "tool" and p.availability and p.currency.value == "CZK"
                and p.discount_percent.value >= 15 and not (pref and pref.hidden)
                and timedelta(0) <= now-s.timestamp <= timedelta(days=1)):
            count += 1
    return count


def _report(ledger, end):
    rows = []
    scale = Decimal(1)
    for _ in range(6):
        month = end.isoformat()[:7]
        t = ledger["totals"].get(month, {})
        saving = t.get("savings")
        scale = max(scale, abs(Decimal(saving or 0)))
        rows.append((month, t.get("spent", "0"), saving))
        end = end.replace(day=1) - timedelta(days=1)
    month, spent, saved = rows[0]
    delta = Decimal(spent) - Decimal(rows[1][1])
    summary = f'Výdaje {spent} Kč · změna proti minulému měsíci {delta:+} Kč · úspora '
    summary += f"{saved} Kč" if saved is not None else "bez srovnání"
    html = [f'<h1>Price Watch · {month}</h1><p>{summary}</p><h2>Výdaje a vývoj úspor</h2>']
    for label, amount, saving in reversed(rows):
        value = Decimal(saving or 0)
        width = round(260 * abs(value) / scale)
        color = "#11785b" if value >= 0 else "#bd472c"
        caption = "bez srovnání" if saving is None else saving + " Kč"
        html.append(f'<p>{label} · nákupy {amount} Kč · úspora {caption}</p>'
                    f'<div style="background:{color};height:10px;width:{width}px"></div>')
    for field, heading in (("category", "Kategorie"), ("shop", "Obchody")):
        groups = defaultdict(Decimal)
        for e in ledger["entries"]:
            if e["day"].startswith(month):
                groups[e.get(field, "Neuvedeno")] += Decimal(e["paid"])
        html.append(f"<h2>{heading}</h2>")
        for name, amount in sorted(groups.items(), key=lambda pair: -pair[1]):
            html.append(f"<p>{escape(name)} · {amount} Kč</p>")
    return month, summary, "".join(html)


def _monthly(app, now, client, ledger):
    local = now.astimezone(app.zone)
    if not app.weekly_entity or local.day != 1 or local.hour < 8:
        return "waiting"
    month, summary, body = _report(ledger, local.date() - timedelta(days=1))
    path = app.path.with_name("monthly-report.json")
    previous = json.loads(path.read_text("utf8")) if path.exists() else {}
    if previous.get("month") == month:
        return previous["status"]
    _write(path, dict(month=month, status="uncertain"))
    url = app.dashboard_url or _DASHBOARD
    client.call_service("smtp", "send_message", dict(entity_id=app.weekly_entity,
        title="Price Watch · Měsíční přehled " + month, message=summary + "\n" + url,
        html='<div style="font:16px Arial;color:#183748;max-width:660px;margin:auto">' + body +
             f'<a href="{escape(url)}">Otevřít Price Watch</a></div>'))
    _write(path, dict(month=month, status="accepted"))
    return "accepted"


def _household(app, now, client):
    stats = app.diagnostics.stats
    try:
        ledger = app.shopping.view(now)
        stats["monthly"] = _monthly(app, now, client, ledger)
    except HomeAssistantError:
        stats["monthly"] = "uncertain"
    except _ERRORS:
        stats["monthly"] = "error"
        return
    try:
        due = [e for e in ledger["entries"] if e["asset"] and e["due"]]
        message = "\n".join(f'{e["until"]} · {e["name"]}' for e in due)
        if message != app.diagnostics.state.get("warranty", ""):
            data = dict(notification_id="price_watch_warranty", title="Price Watch · Záruky do 30 dnů", message=message)
            client.call_service("persistent_notification", "create" if message else "dismiss",
                                data if message else dict(notification_id=data["notification_id"]))
            app.diagnostics.state["warranty"] = message
        t = ledger["totals"][ledger["today"][:7]]
        for key, name, value, unit in (
            ("monthly_spend", "Měsíční výdaje", t["spent"], "Kč"),
            ("monthly_savings", "Měsíční úspory", t["savings"], "Kč"),
            ("inventory_value", "Pořizovací cena vybavení", ledger["value"], "Kč"),
            ("expiring_warranties", "Končící záruky", len(due), "ks"),
            ("budget_remaining", "Zbývající rozpočet", t["remaining"], "Kč"),
            ("accessory_deals", "Výhodné příslušenství", _deals(app, now, ledger), "ks"),
        ):
            client.set_state("sensor.price_watch_" + key, "unknown" if value is None else str(value),
                             dict(friendly_name="Price Watch · " + name, unit_of_measurement=unit))
        stats["household"] = "ok"
    except (*_ERRORS, HomeAssistantError):
        stats["household"] = "error"
