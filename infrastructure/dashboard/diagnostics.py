"""Persist bounded recovery evidence without storing notification contents."""

import json
import logging
from datetime import datetime, timedelta

from core.provider import ProviderDataError, ProviderProductNotFoundError
from infrastructure.homeassistant import HomeAssistantError
from infrastructure.providers.lidl import LidlParksideCatalog
from infrastructure.providers.lidl.provider import LidlForeignBrandError

_LOG = logging.getLogger(__name__)


class _Diagnostics:
    """Single scheduler writer with atomic, read-only Ingress snapshots."""

    def __init__(self, path):
        self.file = path.with_name("diagnostics.json")
        self.state = {}
        self.stats = {}

    def _read(self):
        if not self.file.exists():
            return {}
        state = json.loads(self.file.read_text("utf8"))
        if (not isinstance(state, dict) or not isinstance(state.get("history"), list)
                or not all(isinstance(row, dict) for row in state["history"])
                or not isinstance(state.get("queue"), dict)
                or type(state.get("baseline", 0)) is not int
                or type(state.get("discovery_attempts", 0)) is not int):
            raise ValueError("invalid diagnostics")
        for at, attempts in state["queue"].values():
            if datetime.fromisoformat(at).tzinfo is None or attempts not in (1, 2):
                raise ValueError("invalid retry counter")
        return state

    def report(self):
        return {"history": self._read().get("history", [])}

    def begin(self, now):
        try:
            self.state = self._read()
            self.state["queue"] = {url: row for url, row in self.state.get("queue", {}).items()
                                   if LidlParksideCatalog.accepts_brand_prefix(url)
                                   and datetime.fromisoformat(row[0]).timestamp() >= now.timestamp() - 86400}
            deadline = self.state.get("next_discovery")
            due = bool(deadline and now.timestamp() >= datetime.fromisoformat(deadline).timestamp())
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError):
            _LOG.warning("Diagnostics unavailable, rebuilding on next cycle")
            self.state, due = {}, False
        self.stats = dict(checked_at=now.isoformat(), checked=0, success=0, recovered=0,
                          network=0, malformed=0, removed=0, exhausted=0)
        return due

    def due(self, now):
        return {url for url, (at, _) in self.state.get("queue", {}).items()
                if datetime.fromisoformat(at).timestamp() <= now.timestamp()}

    def observe(self, references, products, errors, now):
        if not self.stats:
            return
        queue = self.state.setdefault("queue", {})
        successful = {p.url for p in products}
        missing = {e.url for e in errors if isinstance(e, ProviderProductNotFoundError)}
        foreign = {e.url for e in errors if isinstance(e, LidlForeignBrandError)}
        malformed = sum(isinstance(e, ProviderDataError) for e in errors) - len(foreign)
        self.stats["checked"] += len(references)
        self.stats["success"] += len(successful)
        self.stats["removed"] += len(missing)
        self.stats["malformed"] += malformed
        self.stats["network"] += len(errors) - len(missing) - malformed - len(foreign)
        self.stats["foreign_brand"] = self.stats.get("foreign_brand", 0) + len(foreign)
        for ref in references:
            previous = queue.pop(ref.url, None)
            if ref.url in successful:
                self.stats["recovered"] += int(previous is not None)
            elif errors and ref.url not in missing and ref.url not in foreign:
                attempts = int(previous[1]) if previous else 0
                if attempts < 2:
                    when = now + timedelta(minutes=(5, 20)[attempts])
                    queue[ref.url] = [when.isoformat(), attempts + 1]
                else:
                    self.stats["exhausted"] += 1

    def inventory(self, visible, missing, now):
        self.stats.update(visible=len(visible), missing=missing,
            stale=sum(now - s.timestamp > timedelta(hours=24) for s in visible),
            no_photo=sum(not s.product.image_url for s in visible))

    def discovery(self, count, failed, now):
        baseline = self.state.get("baseline", 0)
        abnormal = not failed and (count == 0 or count * 10 <= baseline * 7)
        self.state.update(discovered=count, discovery_error=failed, abnormal=abnormal,
                          discovered_at=now.isoformat())
        if failed or abnormal:
            attempts = self.state.get("discovery_attempts", 0)
            delay = 15 if attempts == 0 else 60
            self.state.update(discovery_attempts=attempts + 1,
                              next_discovery=(now + timedelta(minutes=delay)).isoformat())
        else:
            self.state.update(baseline=count, discovery_attempts=0, next_discovery=None)

    def finish(self, client, version, health, digest, published):
        state, stats = self.state, self.stats
        delivery = health.last_digest_delivery
        queue = state.setdefault("queue", {})
        layout = stats["malformed"] >= 3 and stats["malformed"] * 4 >= stats["checked"]
        stats.update(version=version, health=health.status.value, digest=digest,
                     last_accepted=delivery.delivered_at.isoformat() if delivery else None,
                     queued=len(queue), possible_layout_change=layout, published=published,
                     next_retry=min((row[0] for row in queue.values()), default=None))
        for field in ("baseline", "discovered", "discovered_at", "discovery_error", "abnormal", "next_discovery"):
            stats[field] = state.get(field)
        warning = (layout or stats["abnormal"] or stats["discovery_error"] or not published
                   or stats["health"] != "ok" or stats["queued"] or stats["exhausted"])
        stats["status"] = "warning" if (warning or stats.get("care", {}).get("status", "ok") != "ok"
                                         or stats.get("weekly") in ("error", "uncertain")
                                         or stats.get("monthly") in ("error", "uncertain")
                                         or stats.get("receipt_mail") in ("error", "full")
                                         or stats.get("household") == "error") else "ok"
        issue = "catalog" if stats["abnormal"] else "layout" if layout else None
        if issue != state.get("notice"):
            try:
                data = {"notification_id": "price_watch_diagnostics"}
                if issue:
                    message = ("Počet položek v katalogu výrazně klesl." if issue == "catalog"
                               else "Více nabídek nelze přečíst. Obchod mohl změnit strukturu stránek.")
                    data.update(title="Price Watch · Diagnostika", message=message)
                client.call_service("persistent_notification", "create" if issue else "dismiss", data)
                state["notice"] = issue
            except HomeAssistantError:
                _LOG.warning("Diagnostic notice failed")
        state["history"] = [stats, *state.get("history", [])[:11]]
        try:
            temp = self.file.with_suffix(".tmp")
            temp.write_text(json.dumps(state), encoding="utf8")
            temp.replace(self.file)
            client.set_state("sensor.price_watch_diagnostics", stats["status"],
                             dict(stats, friendly_name="Price Watch Diagnostics"))
        except (OSError, HomeAssistantError):
            _LOG.warning("Price Watch diagnostics write or publication failed")
            return False
        return True
