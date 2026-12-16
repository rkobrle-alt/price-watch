"""Chronological price forecasts, coverage gates and recurring seasons."""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest

from core.forecasting import forecast
from core.notifications import DailyDiscountDigest
from core.pricing import PriceHistoryEngine
from infrastructure.notifications.homeassistant.html_digest import _render_html
from tests.unit.pricing.test_price_history import NOW, PRAGUE, observation


TODAY = NOW.date()
DAY = timedelta(days=1)


def series(days, low_days=()):
    return {TODAY - i * DAY: Decimal(75 if i in low_days else 100) for i in range(days)}


def test_no_lookahead_and_minimum_history():
    assert forecast(series(29), TODAY, True).low is None
    h = series(30)
    a = forecast(h, TODAY, True)
    assert a.weeks == 4 and a.low == 100 and a.confidence == "nízká"
    assert forecast(h | {TODAY + DAY: Decimal(1)}, TODAY, True) == a
    assert forecast(h, TODAY, False).low is None
    assert forecast(series(100), TODAY, True).confidence == "střední"
    assert forecast(series(100, [5]), TODAY, True).typical_fall == 25
    assert forecast(series(100, [5]), TODAY, True).cheaper_weeks == 1
    assert forecast(series(100) | {TODAY: Decimal(0)}, TODAY, True).low is None
    gaps = series(100)
    for i in range(1, 7):
        del gaps[TODAY - i * DAY]
    assert forecast(gaps, TODAY, True).low is None


def test_regular_discount_duration_weekday_and_forecast():
    lows = {i-j for i in range(10,100,14) for j in range(3)}
    a = forecast(series(100, lows), TODAY, True)
    assert a.window == (TODAY+3*DAY, TODAY+5*DAY)
    assert a.weekday == (TODAY+4*DAY).weekday()
    assert a.duration == 3 and a.interval == 14 and a.typical_low == 75
    assert a.drops == 7 and a.low == 75
    assert forecast(series(100, lows | {0}), TODAY, True).window is None
    assert forecast(series(100, [7,20,45,75]), TODAY, True).weekday is None
    assert forecast(series(100, [7,20,45,75]), TODAY, True).window is None


def test_seasonality_requires_repeated_years_and_adequate_coverage():
    h = {date(y,m,d): Decimal(70 if m == 11 else 100)
         for y in (2024,2025) for m in range(1,13) for d in range(1,16)}
    one = forecast(h, date(2024,12,31), False)
    assert not one.seasonal and one.years == 1
    both = forecast(h, TODAY, False)
    assert both.seasonal == (11,) and both.years == 2
    assert len(both.months) == 12 and both.months[-2] == ("2025-11", Decimal(70), 15)


def test_mail_and_engine_share_outlook():
    current = observation()
    history = tuple(observation("70" if day%14==10 else "100", day) for day in range(1,90))
    a = PriceHistoryEngine(PRAGUE).assess(current, history, NOW)
    d = DailyDiscountDigest(TODAY, NOW, (current.product,), "Text", price_assessments=(a,))
    html = _render_html(d)
    assert "Odhad minima" in html and "Možné zlevnění" in html and "70 Kč" in html
    assert "Odhad minima" not in _render_html(replace(d, price_assessments=()))
    with pytest.raises(TypeError):
        replace(a, outlook=1)
