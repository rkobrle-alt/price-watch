"""Single-writer smart alert ledger and immediate batch delivery."""

import json
import logging
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from core.domain import Percentage
from core.notifications import DailyDiscountDigest, NotificationDeliveryRejectedError, NotificationError
from core.smart_alerts import AlertState, decide_alert
from core.state import StateSnapshot, StateStoreError
from core.watch import DigestWatchPolicy, DigestWatchPreferenceSource
from infrastructure.notifications.homeassistant import HomeAssistantDailyDiscountDigestChannel
from infrastructure.persistence.sqlite import SqlitePriceHistoryAssessmentSource, SqliteStateStore
from infrastructure.smart_alerts.mobile import MobilePush

_LOG = logging.getLogger(__name__)


class SmartAlerts:
    """Reserve independent price episodes before a single external handoff."""

    def __init__(self, path: Path, source: DigestWatchPreferenceSource,
                 channel: HomeAssistantDailyDiscountDigestChannel, threshold: Percentage,
                 mobile: MobilePush | None = None) -> None:
        """Share catalog evidence without changing the catalog schema."""
        self.file = path.with_name("smart-alerts.json")
        self.store = SqliteStateStore(path)
        self.zone = ZoneInfo("Europe/Prague")
        self.history = SqlitePriceHistoryAssessmentSource(path, self.zone)
        self.source = source
        self.channel = channel
        self.mobile = mobile
        self.threshold = threshold

    def _save(self, state: dict, file: Path) -> None:
        temp = file.with_suffix(".tmp")
        temp.write_text(json.dumps(state), encoding="utf8")
        temp.replace(file)

    def process(self, snapshots: tuple[StateSnapshot, ...], now: datetime) -> None:
        """Isolate operational failures from normal catalog and daily workflows."""
        try:
            latest = {s.product.id: s for s in snapshots}
            self._process(tuple(latest.values()), now)
        except (OSError, ValueError, TypeError, StateStoreError):
            _LOG.exception("Smart alert preparation failed")

    def _process(self, snapshots: tuple[StateSnapshot, ...], now: datetime) -> None:
        policy = DigestWatchPolicy(self.source.resolve(snapshots))
        candidates = tuple(s for s in snapshots if policy.selected(s.product, self.threshold))
        evidence = {a.product_id: a for a in self.history.assess(candidates, now)} if candidates else {}
        if self.mobile is not None:
            try:
                self._deliver(snapshots, now, policy, evidence, self.file.with_name("mobile-alerts.json"), self.mobile)
            except (OSError, ValueError, TypeError, StateStoreError):
                _LOG.warning("Mobile alerts unavailable")
        self._deliver(snapshots, now, policy, evidence, self.file, self.channel)

    def _deliver(self, snapshots, now, policy, evidence, file, channel):
        state = json.loads(file.read_text("utf8")) if file.exists() else {}
        if not isinstance(state, dict):
            raise ValueError("Invalid smart alert ledger")
        groups = {}
        original = state.copy()
        for s in snapshots:
            p = s.product
            key = str(p.id.value)
            prior = AlertState(**state.get(key, {}))
            assessment = evidence.get(p.id)
            recent = self.store.history(p.id, limit=2) if assessment else ()
            previous = recent[-2] if len(recent) == 2 else None
            event = decide_alert(s, previous, policy, self.threshold,
                                 assessment and assessment.rating, now, prior)
            if event.target or event.deal:
                heading = "Cílová cena dosažena" if event.target else "Mimořádná sleva"
                if event.target and event.deal:
                    heading = "Cílová cena dosažena i mimořádná sleva"
                groups.setdefault(heading, []).append((s, event, prior))
            elif event.state == AlertState():
                state.pop(key, None)
            else:
                state[key] = asdict(event.state)
        if state != original:
            self._save(state, file)
        for heading, items in groups.items():
            for offset in range(0, len(items), 15):
                batch = items[offset:offset + 15]
                observations = tuple(s for s, _, _ in batch)
                digest = self._message(observations, policy, evidence, now, heading)
                for s, event, _ in batch:
                    state[str(s.product.id.value)] = asdict(event.state)
                self._save(state, file)
                try:
                    channel.send_alert(digest, heading)
                except NotificationDeliveryRejectedError:
                    for s, event, prior in batch:
                        state[str(s.product.id.value)] = asdict(AlertState(prior.target, prior.deal, event.deal))
                    self._save(state, file)
                    _LOG.warning("Smart alert rejected before execution")
                except NotificationError:
                    _LOG.warning("Smart alert delivery uncertain, claim retained")
                else:
                    _LOG.info("Smart alert accepted by HA for %d products", len(batch))

    def _message(self, observations: tuple[StateSnapshot, ...], policy: DigestWatchPolicy,
                 evidence: dict, now: datetime, heading: str) -> DailyDiscountDigest:
        products = tuple(s.product for s in observations)
        lines = [heading]
        for p in products:
            rule = policy.preference(p)
            target = rule and rule.target_price
            lines.extend(("", p.name, f"{p.current_price.amount} {p.currency.value} · sleva {p.discount_percent.value:.1f} %"))
            if target:
                lines.append(f"Cíl {target.amount} {target.currency.value}")
            lines.append(p.url)
        return DailyDiscountDigest(now.astimezone(self.zone).date(), now, products, "\n".join(lines),
                                   price_assessments=tuple(evidence[p.id] for p in products),
                                   watch_preferences=policy.preferences)
