"""Catalog projection and atomic per-field preferences shared with daily preparation."""

import json
import logging
import re
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import RLock
from uuid import UUID
from zoneinfo import ZoneInfo

from core.advice import recommend
from core.domain import Currency, Money, ProductId
from core.pricing import PriceHistoryEngine
from core.shopping import alternatives, compare_prices, compare_stores, personal_picks
from infrastructure.dashboard.shops import _refresh_stores, _store_data
from core.state import LatestSnapshotReader, StateSnapshot, StateStoreError
from core.watch import DigestWatchPolicy, DigestWatchPreferences, WatchProductPreference
from infrastructure.persistence.sqlite import SqlitePriceHistoryAssessmentSource, SqliteStateStore
from infrastructure.providers.lidl import LidlWatchPreferenceSource, LidlParksideCatalog
from infrastructure.dashboard.events import _calendar, _new_pages, _refresh
from infrastructure.dashboard.shopping import _Shopping
from infrastructure.dashboard.household import _household
from infrastructure.dashboard.mail import _poll
from infrastructure.dashboard.weekly import _scheduled
from infrastructure.dashboard.diagnostics import _Diagnostics


class Dashboard:
    """Expose the shared catalog and resolve edits without restarting the monitor."""

    def __init__(self, path: Path, reader: LatestSnapshotReader, base: LidlWatchPreferenceSource,
                 weekly_entity: str | None = None, campaign_client=None, shop_client=None,
                 dashboard_url: str = "") -> None:
        """Bind existing stores without touching disk at composition time."""
        self.path = path
        self.weekly_entity = weekly_entity
        self.dashboard_url = dashboard_url
        self.campaign_client = campaign_client
        self.shop_client = shop_client
        self.reader = reader
        self.base = base
        self.file = path.with_name("dashboard-watch.json")
        self.lock = RLock()
        self.zone = ZoneInfo("Europe/Prague")
        self.shopping = _Shopping(path, self.zone)
        self.diagnostics = _Diagnostics(path)
        self._scores = {}
        self._score_lock = RLock()

    def scheduled(self, now, client):
        """Run independent care and weekly delivery after normal processing."""
        if self.campaign_client is not None:
            _refresh(self, now)
        _scheduled(self, now, client, self.weekly_entity)
        _household(self, now, client)
        self.shopping.mail_status = _poll(self.shopping, now)
        self.diagnostics.stats["receipt_mail"] = self.shopping.mail_status
        if self.shop_client is not None:
            _refresh_stores(self.path, self.shop_client, now)
            self.diagnostics.stats["shops"] = _store_data(self.path, now)[1]

    def capture_label(self, product, amount):
        """Store only explicit shop labels, bound to one exact observation."""
        if amount is None:
            return
        file = self.path.parent / "labels" / str(product.id.value)
        try:
            file.parent.mkdir(exist_ok=True)
            temp = file.with_suffix(".tmp")
            temp.write_text(json.dumps([product.created_at.isoformat(), str(amount)]), "utf8")
            temp.replace(file)
        except OSError:
            logging.warning("Could not save shop price label")

    def watches(self, snapshots, policy):
        """Default both watches to favorite status unless explicitly overridden."""
        with self.lock:
            edits = self._read()
        flags = {}
        for s in snapshots:
            rule = policy.preference(s.product)
            default = bool(rule and rule.favorite)
            fields = edits.get(str(s.product.id.value), {})
            flags[s.product.id] = {k: fields.get(k, default) for k in ("stock", "record")}
        return flags

    def _read(self) -> dict:
        return json.loads(self.file.read_text("utf8")) if self.file.exists() else {}

    def target_ids(self) -> set[str]:
        """Return active target link identities for bounded priority refresh."""
        with self.lock:
            if not self.base.seed_references() and not self.file.exists():
                return set()
        try:
            snapshots = self.reader.latest_snapshots()
            ids = {r.product_id for r in self.resolve(snapshots).product_rules if r.target_price and not r.hidden}
        except (OSError, ValueError, TypeError, StateStoreError):
            return set()
        return {s.product.url.split("?")[0].split("#")[0].rsplit("/", 1)[-1]
                for s in snapshots if s.product.id in ids}

    def resolve(self, snapshots: tuple[StateSnapshot, ...]) -> DigestWatchPreferences:
        """Merge field overrides with v1.6 options for this exact observation set."""
        base = self.base.resolve(snapshots)
        inherited = {p.product_id: p for p in base.product_rules}
        with self.lock:
            edits = self._read()
        rules = []
        for snapshot in snapshots:
            product = snapshot.product
            old = inherited.get(product.id)
            fields = edits.get(str(product.id.value), {})
            favorite = fields.get("favorite", bool(old and old.favorite))
            hidden = fields.get("hidden", bool(old and old.hidden))
            target = old and old.target_price
            if "target" in fields:
                value = fields["target"]
                target = Money(Decimal(value[0]), Currency(value[1])) if value else None
            if favorite or hidden or target:
                rules.append(WatchProductPreference(product.id, favorite, target, hidden))
        return DigestWatchPreferences(tuple(rules), base.category_rules, base.included_categories)

    def edit(self, data: dict) -> dict:
        """Accept a single validated change for an existing SKU."""
        if not isinstance(data, dict) or set(data) != {"id", "field", "value"}:
            raise ValueError
        key, field, value = data["id"], data["field"], data["value"]
        identifier = ProductId(UUID(str(key)))
        snapshot = SqliteStateStore(self.path).load(identifier)
        if snapshot is None or key != str(identifier.value):
            raise ValueError
        if field == "target":
            if value is not None:
                if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,9}(?:[.][0-9]{1,2})?", value):
                    raise ValueError
                value = [value, snapshot.product.currency.value]
        elif field not in ("favorite", "hidden", "reset", "stock", "record") or not isinstance(value, bool):
            raise ValueError
        with self.lock:
            edits = self._read()
            if field == "reset":
                edits.pop(key, None)
            else:
                edits.setdefault(key, {})[field] = value
            temp = self.file.with_suffix(".tmp")
            temp.write_text(json.dumps(edits), encoding="utf8")
            temp.replace(self.file)
        return {"saved": True}

    def _opening(self, now: datetime) -> dict:
        # App observations are appended by a single chronological writer.
        prices = {}
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            for key, raw in db.execute("SELECT product_id,snapshot FROM observations ORDER BY sequence DESC"):
                record = json.loads(raw)
                at = datetime.fromisoformat(record["timestamp"])
                if at < now - timedelta(hours=24):
                    break
                product = record["product"]
                if at <= now and product["availability"]:
                    price = product["current_price"]
                    prices[key, price["currency"]] = Decimal(price["amount"])
        return prices

    def _advice(self, snapshots, now):
        # Reuse only results for unchanged fresh samples on the same local day.
        day = now.astimezone(self.zone).date()
        fresh = {(s.product.id, s.timestamp, day): s for s in snapshots
                 if s.product.availability and timedelta(0) <= now - s.timestamp <= timedelta(hours=1)}
        with self._score_lock:
            missing = tuple(s for key, s in fresh.items() if key not in self._scores)
            if missing:
                source = SqlitePriceHistoryAssessmentSource(self.path, self.zone)
                for a in source.assess(missing, now):
                    self._scores[a.product_id, a.observed_at, day] = recommend(a)
            self._scores = {key: self._scores[key] for key in fresh}
            return {key[0]: value for key, value in self._scores.items()}

    def catalog(self, now: datetime) -> dict:
        """Project latest offers and same-currency net decreases in the last day."""
        snapshots = self.reader.latest_snapshots()
        policy = DigestWatchPolicy(self.resolve(snapshots))
        opening = self._opening(now)
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            recent = _new_pages(db, now)
        watches = self.watches(snapshots, policy)
        advice = self._advice(snapshots, now)
        visible = tuple(s for s in snapshots if not ((pref := policy.preference(s.product)) and pref.hidden))
        related = alternatives(visible, now)
        offers, shops = _store_data(self.path, now)
        external = compare_stores(visible, offers, now)
        items = []
        for s in snapshots:
            p = s.product
            key, currency = str(p.id.value), p.currency.value
            price = p.current_price.amount
            rule = policy.preference(p)
            target = rule and rule.target_price
            start = opening.get((key, currency), price)
            tip = advice.get(p.id) or recommend(None)
            items.append(dict(
                score=tip.score, action=tip.action, reason=tip.reason,
                alternatives=related.get(p.id, []),
                shops=external.get(p.id, []),
                firstSeen=recent.get(LidlParksideCatalog.page_key(p.url)),
                id=key, name=p.name, url=p.url, image=p.image_url, price=str(price),
                currency=currency, available=p.availability, discount=str(p.discount_percent.value),
                reference=str(p.original_price.amount) if p.original_price else None,
                observed=s.timestamp.isoformat(), categories=policy.categories(p),
                favorite=bool(rule and rule.favorite), hidden=bool(rule and rule.hidden),
                **watches[p.id],
                target=str(target.amount) if target else None,
                targetCurrency=target.currency.value if target else currency,
                status=policy.target_status(p, s.timestamp, now).value,
                drop=str(max(0, start - price)) if p.availability and s.timestamp <= now else "0",
            ))
        hidden = {LidlParksideCatalog.page_key(r["url"]) for r in items if r["hidden"]}
        try:
            picks = personal_picks(snapshots, policy, self.shopping.view(now), now)
        except (OSError, ValueError, TypeError, KeyError, ArithmeticError):
            logging.warning("Shopping recommendations unavailable")
            picks = None
        return {"items": items, "asOf": now.isoformat(), "calendar": _calendar(self, now, hidden),
                "shops": shops, "recommendations": picks}

    def history(self, key: str, now: datetime) -> dict:
        """Return available same-currency daily closes and the existing value rating."""
        history = SqliteStateStore(self.path).history(ProductId(UUID(key)))
        if not history:
            raise ValueError
        last = history[-1]
        assessment = PriceHistoryEngine(self.zone).assess(last, history, now)
        points = {}
        for s in sorted(history, key=lambda x: x.timestamp.astimezone(UTC)):
            if s.timestamp <= now and s.product.availability and s.product.currency == last.product.currency:
                points[s.timestamp.astimezone(self.zone).date().isoformat()] = str(s.product.current_price.amount)
        label = self.path.parent / "labels" / key
        advertised = None
        if label.exists():
            at, value = json.loads(label.read_text("utf8"))
            if at == last.product.created_at.isoformat():
                advertised = Decimal(value)
        samples = sorted((s.timestamp, s.product.current_price.amount, s.product.availability)
                         for s in history if s.product.currency == last.product.currency and s.timestamp <= now)
        comparison = compare_prices(samples, self.zone, advertised) if samples else None
        return dict(points=list(points.items()), rating=assessment.rating.value,
                    comparison=json.loads(json.dumps(comparison, default=str)),
                    outlook=json.loads(json.dumps(asdict(assessment.outlook), default=str)),
                    minimum=str(assessment.minimum_90.amount) if assessment.minimum_90 else None,
                    usual=str(assessment.usual_price.amount) if assessment.usual_price else None)
