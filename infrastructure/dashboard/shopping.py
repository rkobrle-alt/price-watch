"""Single installation shopping ledger with revision-checked atomic writes."""

import hashlib
import json
import re
from datetime import date, datetime, time
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from threading import RLock
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from core.domain import Currency, ProductId
from core.pricing import PriceHistoryEngine
from core.shopping import monthly_totals
from infrastructure.dashboard.household import _project
from infrastructure.persistence.sqlite import SqliteStateStore


def _amount(raw):
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{1,9}(?:[.][0-9]{1,2})?", raw):
        raise ValueError
    return str(Decimal(raw))


def _label(raw):
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 160 or not raw.isprintable():
        raise ValueError
    return " ".join(raw.split())


class _Shopping:
    def __init__(self, path: Path, zone: ZoneInfo):
        self.path = path
        self.zone = zone
        self.file = path.with_name("shopping.json")
        self.lock = RLock()
        self.mail_settings = None
        self.mail_status = "off"

    def _load(self):
        return json.loads(self.file.read_text("utf8")) if self.file.exists() else {
            "revision": 0, "items": {}, "budgets": {}, "entries": [],
        }

    def view(self, now: datetime, command=None):
        today = now.astimezone(self.zone).date()
        with self.lock:
            state = self._load()
            if command is not None:
                self._apply(state, command, today)
                state["revision"] += 1
                temp = self.file.with_suffix(".tmp")
                temp.write_text(json.dumps(state), encoding="utf8")
                temp.replace(self.file)
        _project(state, today)
        state.pop("mailSeen", None)
        state.pop("mailDone", None)
        state["mailStatus"] = self.mail_status
        months = {today.isoformat()[:7]: []}
        for month in state["budgets"]:
            months.setdefault(month, [])
        for entry in state["entries"]:
            months.setdefault(entry["day"][:7], []).append(entry)
        totals = {m: monthly_totals(lines, state["budgets"].get(m)) for m, lines in months.items()}
        return dict(**state, today=today.isoformat(), totals=totals)

    def _apply(self, state, cmd, today):
        if not isinstance(cmd, dict) or type(cmd.get("revision")) is not int:
            raise ValueError
        if cmd["revision"] != state["revision"]:
            raise FileExistsError("stale shopping revision")
        action, key = cmd.get("action"), cmd.get("id")
        if not isinstance(key, str):
            raise ValueError
        items = state["items"]
        if action == "dismissMail" or (action == "receipt" and cmd.get("draft")):
            draft = key if action == "dismissMail" else cmd["draft"]
            if not state.get("inbox", {}).pop(draft, None):
                raise ValueError
            state["mailDone"] = (state.get("mailDone", []) + [draft])[-5000:]
            if action == "dismissMail":
                return
        if action == "asset":
            entry = next((e for e in state["entries"] if e["key"] == key), None)
            until = cmd.get("until")
            if (not entry or type(cmd.get("asset")) is not bool or not isinstance(until, str)
                    or (until and date.fromisoformat(until) < date.fromisoformat(entry["day"]))
                    or cmd.get("kind") not in ("tool", "charger", "battery")
                    or cmd.get("family") not in ("?", "12", "20")):
                raise ValueError
            entry.update(asset=cmd["asset"], until=until, kind=cmd["kind"], family=cmd["family"],
                         category=_label(cmd.get("category")), shop=_label(cmd.get("shop")))
            return
        if action == "receipt":
            self._receipt(state, cmd, today)
            return
        if action == "shipping":
            rates = {}
            for shop in ("lidl", "hometrio", "risesnu", "nejlevnejsizbozi"):
                if shop in ("risesnu", "nejlevnejsizbozi") and shop not in cmd:
                    continue
                rate = cmd.get(shop)
                if not isinstance(rate, dict):
                    raise ValueError
                rates[shop] = dict(fee=_amount(rate.get("fee")),
                                   free=None if rate.get("free") is None else _amount(rate["free"]))
            state["shipping"] = rates
            return
        if action == "resetShipping":
            state.pop("shipping", None)
            return
        if action == "disown":
            if not state.get("gear", {}).pop(key, None):
                raise ValueError
            return
        if action == "budget":
            if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", key) or "amount" not in cmd:
                raise ValueError
            if cmd["amount"] is None:
                state["budgets"].pop(key, None)
            else:
                state["budgets"][key] = _amount(cmd["amount"])
            return
        if action == "undo":
            entry = next((e for e in state["entries"] if e["key"] == key), None)
            if not entry:
                raise ValueError
            state["entries"].remove(entry)
            if entry["listed"]:
                items.setdefault(entry["id"], entry["listed"])
            return
        if action == "remove" and key in items:
            del items[key]
            return
        qty = cmd.get("qty")
        if action not in ("list", "buy", "own", "system") or type(qty) is not int or not 1 <= qty <= 999:
            raise ValueError
        identifier = ProductId(UUID(key))
        store = SqliteStateStore(self.path)
        snapshot = store.load(identifier)
        if not snapshot or str(identifier.value) != key or snapshot.product.currency != Currency.CZK:
            raise ValueError
        name = snapshot.product.name
        if action in ("own", "system"):
            family, kind = cmd.get("family"), cmd.get("kind")
            if family not in ("12", "20", "?") or kind not in ("tool", "battery", "charger"):
                raise ValueError
            if action == "system":
                state.setdefault("systems", {})[key] = family
                return
            state.setdefault("gear", {})[key] = dict(name=name, family=family, kind=kind, qty=qty)
            return
        if action == "list":
            items[key] = dict(name=name, qty=qty)
            return
        day = date.fromisoformat(cmd.get("day", ""))
        if day > today or day.year < 2:
            raise ValueError
        paid = _amount(cmd.get("paid"))
        at = datetime.combine(day, time.min, self.zone)
        evidence = PriceHistoryEngine(self.zone).assess(snapshot, store.history(identifier), at)
        baseline = None
        if evidence.prior_days >= 7 and evidence.usual_price and evidence.usual_price.amount > 0:
            baseline = str((evidence.usual_price.amount * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        state["entries"].append(dict(key=str(uuid4()), id=key, name=name, day=day.isoformat(),
            qty=qty, paid=paid, baseline=baseline, listed=items.pop(key, None)))

    def _receipt(self, state, cmd, today):
        shop = _label(cmd.get("shop"))
        number = _label(cmd.get("number") or "-")
        day = date.fromisoformat(cmd.get("day", ""))
        rows = cmd.get("rows")
        if not isinstance(rows, list) or not 1 <= len(rows) <= 60 or day > today or day.year < 2:
            raise ValueError
        total = Decimal(_amount(cmd.get("total")))
        amounts = []
        for row in rows:
            if (not isinstance(row, dict) or type(row.get("qty")) is not int or not 1 <= row["qty"] <= 999
                    or not isinstance(row.get("id"), str)):
                raise ValueError
            amounts.append(Decimal(_amount(row.get("paid"))))
        if sum(amounts) != total or total <= 0:
            raise ValueError
        # Ignore OCR spelling differences and row order when detecting repeat scans.
        identity = [shop.casefold(), day.isoformat(), number.casefold(), sorted(int(a*100) for a in amounts)]
        fingerprint = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        if any(e.get("receipt") == fingerprint for e in state["entries"]):
            raise FileExistsError("duplicate receipt")
        for row in rows:
            if row["id"]:
                self._apply(state, dict(action="buy", revision=state["revision"], day=day.isoformat(),
                                        id=row["id"], qty=row["qty"], paid=row["paid"]), today)
            else:
                state["entries"].append(dict(key=str(uuid4()), id="", name=_label(row.get("name")),
                    day=day.isoformat(), qty=row["qty"], paid=_amount(row["paid"]), baseline=None, listed=None))
            state["entries"][-1].update(receipt=fingerprint, shop=shop)
            entry = state["entries"][-1]
            if row.get("weight"):
                weight = row["weight"]
                if not isinstance(weight, str) or not re.fullmatch(r"\d{1,4}(?:\.\d{1,3})?", weight) or Decimal(weight) <= 0:
                    raise ValueError
                entry.update(weight=weight, baseline=None)
            if row.get("original"):
                entry["original"] = _label(row["original"])
                entry["retailer"] = shop
                entry["corrected"] = _label(row["name"])
