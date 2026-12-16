"""Local-calendar price estimates from observed daily closes only."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from statistics import median

_DAY = timedelta(days=1)
_LIMIT = Decimal("0.90")


@dataclass(frozen=True, slots=True)
class Outlook:
    """Keep projections separate from observed seasonality and sample counts."""

    low: Decimal | None
    weeks: int
    confidence: str | None
    cheaper_weeks: int
    typical_fall: Decimal | None
    drops: int
    duration: int | None
    typical_low: Decimal | None
    interval: int | None
    window: tuple[date, date] | None
    weekday: int | None
    months: tuple[tuple[str, Decimal, int], ...]
    seasonal: tuple[int, ...]
    years: int


def _months(prices):
    groups = defaultdict(list)
    for day, value in prices.items():
        groups[day.year, day.month].append(value)
    years = defaultdict(dict)
    monthly = []
    for (year, month), values in sorted(groups.items()):
        mid = median(values)
        monthly.append((f"{year:04}-{month:02}", mid, len(values)))
        if len(values) >= 15:
            years[year][month] = mid
    cheap = Counter()
    covered = 0
    for values in years.values():
        if len(values) >= 10:
            covered += 1
            typical = median(values.values())
            cheap.update(m for m, price in values.items() if price <= typical * _LIMIT)
    return tuple(monthly[-12:]), tuple(sorted(m for m, n in cheap.items() if n >= 2)), covered


def _cycles(prices, today, fresh):
    starts, durations, lows = [], [], []
    active = None
    for day, value in sorted(prices.items()):
        previous = prices.get(day - _DAY)
        if previous is None:
            active = None
        elif active is None:
            if value <= previous * _LIMIT:
                active = (day, previous, value)
                starts.append(day)
        elif value > active[1] * _LIMIT:
            durations.append((day - active[0]).days)
            lows.append(active[2])
            active = None
        else:
            active = (active[0], active[1], min(value, active[2]))
    gaps = [(b - a).days for a, b in zip(starts, starts[1:])]
    interval = round(median(gaps)) if len(gaps) >= 2 else None
    duration = round(median(durations)) if len(durations) >= 2 else None
    weekday = window = None
    if len(starts) >= 4:
        day_index, count = Counter(d.weekday() for d in starts).most_common(1)[0]
        if count * 4 >= len(starts) * 3:
            weekday = day_index
    if fresh and interval and active is None and len(lows) >= 2:
        spread = max(abs(gap - interval) for gap in gaps)
        center = starts[-1] + interval * _DAY
        radius = max(1, spread)
        if (spread * 4 <= interval and today < center <= today + 60 * _DAY
                and sum(d >= starts[0] for d in prices) * 5 >= ((today - starts[0]).days + 1) * 4):
            window = (max(today + _DAY, center - radius * _DAY), center + radius * _DAY)
    return starts, duration, interval, window, weekday, lows


def forecast(closes: dict[date, Decimal], today: date, fresh: bool) -> Outlook:
    """Estimate the minimum including today's price and seven future days."""
    prices = {d: p for d, p in closes.items() if d <= today and p > 0}
    months, seasonal, years = _months(prices)
    recent = {d: p for d, p in prices.items() if (today - d).days < 180}
    eligible = fresh and today in recent
    starts, duration, interval, window, weekday, lows = _cycles(recent, today, eligible)
    ratios = []
    for week in range(12):
        end = today - (1 + week * 7) * _DAY
        samples = [recent.get(end - i * _DAY) for i in range(8)]
        if None not in samples:
            ratios.append(min(samples) / samples[-1])
    low = confidence = None
    if eligible and len(ratios) >= 4 and sum(d >= today - 13 * _DAY for d in recent) >= 10:
        estimate = recent[today] * median(ratios)
        confidence = "střední" if len(ratios) >= 8 and max(ratios) - min(ratios) <= Decimal("0.15") else "nízká"
        if window and window[1] <= today + 7 * _DAY:
            estimate = min(estimate, median(lows))
            confidence = "nízká"
        low = estimate.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    typical_low = median(lows) if len(lows) >= 2 else None
    falls = [(1 - r) * 100 for r in ratios if r < 1]
    typical_fall = round(median(falls), 1) if falls else None
    return Outlook(low, len(ratios), confidence, len(falls), typical_fall,
                   len(starts), duration, typical_low, interval, window,
                   weekday, months, seasonal, years)
