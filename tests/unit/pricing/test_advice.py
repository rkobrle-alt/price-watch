"""Shared recommendation boundaries, rarity, and evidence limits."""

from dataclasses import replace
from datetime import timedelta

import pytest

from core.advice import recommend
from core.pricing import PriceHistoryEngine
from tests.unit.pricing.test_price_history import NOW, PRAGUE, observation, prior_days


def assess(price, previous=None):
    return PriceHistoryEngine(PRAGUE).assess(observation(price), prior_days() if previous is None else previous, NOW)


@pytest.mark.parametrize("price,points,label", [
    ("60", 100, "Koupit nyní"), ("85", 90, "Koupit nyní"),
    ("92.50", 75, "Velmi výhodná nabídka"), ("96", 68, "Dobrá cena"),
    ("100", 40, "Doporučuji počkat"), ("107.50", 25, "Doporučuji počkat"),
    ("108", 24, "Nevýhodná nabídka"), ("160", 0, "Nevýhodná nabídka"),
])
def test_score_boundaries(price, points, label):
    tip = recommend(assess(price))
    assert (tip.score, tip.action) == (points, label)


def test_frequency_and_minimum_use_distinct_days():
    a = assess("85", prior_days() + (observation("80", 8),) * 5)
    assert a.days_at_or_below == 1
    assert recommend(a).score == 79
    assert "1 z 8" in recommend(a).reason
    assert recommend(replace(a, days_at_or_below=None)).score == 70
    with pytest.raises(ValueError):
        replace(a, days_at_or_below=9)


def test_abstain_without_fresh_evidence():
    for a in [None, assess("80", ()), assess("5", prior_days("0")),
              PriceHistoryEngine(PRAGUE).assess(observation("80"), prior_days(), NOW + timedelta(hours=2))]:
        assert recommend(a).score is None
