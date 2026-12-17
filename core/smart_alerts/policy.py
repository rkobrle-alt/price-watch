"""Independent target and exceptional-discount episodes for one SKU."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from core.domain import Percentage
from core.pricing import PriceValueRating
from core.state import StateSnapshot
from core.watch import DigestWatchPolicy, WatchTargetStatus


@dataclass(frozen=True)
class AlertState:
    """Remember claimed episodes and definite pre-execution failures."""

    target: str = ""
    deal: bool = False
    retry_deal: bool = False


@dataclass(frozen=True)
class PriceEvent:
    """Describe the next durable state and newly triggered reasons."""

    state: AlertState
    target: bool = False
    deal: bool = False


def decide_alert(current: StateSnapshot, previous: StateSnapshot | None,
                 policy: DigestWatchPolicy, threshold: Percentage,
                 rating: PriceValueRating | None, now: datetime,
                 prior: AlertState, *, historical: bool = False) -> PriceEvent:
    """Trigger once per episode, requiring a real drop for ordinary deals."""
    p = current.product
    rule = policy.preference(p)
    age = now.astimezone(UTC) - current.timestamp.astimezone(UTC)
    if not p.availability or not timedelta(0) <= age <= timedelta(hours=1):
        return PriceEvent(prior)
    if rule and rule.hidden:
        return PriceEvent(prior)
    status = policy.target_status(p, current.timestamp, now)
    target = ""
    if status is WatchTargetStatus.REACHED:
        target = f"{p.currency.value}:{rule.target_price.amount.normalize()}"
    elif status is WatchTargetStatus.CURRENCY_MISMATCH:
        target = prior.target
    hit = bool(target and target != prior.target)
    in_band = historical or (p.original_price is not None and p.discount_percent.value >= threshold.value)
    falling = (previous is not None and previous.product.id == p.id
               and previous.timestamp < current.timestamp
               and previous.product.currency is p.currency
               and previous.product.current_price.amount > p.current_price.amount)
    deal = (in_band and not prior.deal and (falling or prior.retry_deal)
            and rating is PriceValueRating.EXCELLENT and policy.selected(p, threshold))
    return PriceEvent(AlertState(target, in_band and (prior.deal or deal)), hit, deal)
