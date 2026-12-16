"""Evaluate a single SKU and currency against its observed history."""

from datetime import timedelta
from decimal import Decimal
from statistics import median


def compare_prices(rows, zone, advertised=None):
    """Use ordered (time, amount, available) samples, ending with the current one."""
    now, price, available = rows[-1]
    today = now.astimezone(zone).date()
    closes = {}
    low = outage = returned = record = None
    duration = 0
    start = now - timedelta(days=7)
    opening = None
    for at, amount, stock in rows:
        if not stock:
            outage = outage or at
            continue
        if outage:
            returned = at
            duration = int((at - outage).total_seconds() // 60)
            outage = None
        if at >= start and opening is None:
            opening = amount
        if low is not None and amount < low and len(closes) >= 7:
            record = at
        low = amount if low is None else min(low, amount)
        day = at.astimezone(zone).date()
        if day < today:
            closes[day] = amount
    if outage:
        duration = int((now - outage).total_seconds() // 60)
    windows = []
    actual = None
    for days in (30, 60, 90):
        values = [v for day, v in closes.items() if (today - day).days <= days]
        usual = median(values) if len(values) >= 7 else None
        saving = round((usual - price) * 100 / usual, 1) if usual and available else None
        windows.append(dict(days=days, count=len(values), usual=usual, saving=saving))
        actual = saving
    declared = round((advertised - price) * 100 / advertised, 1) if advertised else None
    return dict(windows=windows, advertised=advertised, declared=declared,
                caution=declared is not None and actual is not None and declared - actual >= 10,
                minimum=low, record=record, returned=returned, minutes=duration,
                opening=opening, drop=(opening - price) if opening and available else Decimal(0),
                days=len(closes), first=rows[0][0])
