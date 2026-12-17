"""One SMTP action, bounded HTML, truthful evidence and safe external links."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from applications.homeassistant import parse_homeassistant_options
from applications.homeassistant.composition import _compose_homeassistant
from core.configuration import ConfigurationError
from core.domain import Currency, Money
from core.notifications import DailyDiscountDigest, DigestPromotionPolicy, NotificationError
from core.pricing import PriceHistoryEngine, PriceValueRating
from core.promotions import DailyPromotion
from core.state import StateSnapshot
from core.watch import DigestWatchPreferences, WatchProductPreference
from infrastructure.homeassistant import HomeAssistantError
from infrastructure.notifications.homeassistant import HomeAssistantDailyDiscountDigestChannel
from infrastructure.notifications.homeassistant.html_digest import _render_html, _url, _DASHBOARD
from tests.unit.homeassistant.test_notification_channel import RecordingClient
from tests.unit.homeassistant_app.helpers import create_options
from tests.unit.notifications.test_personal_watch import product
from tests.unit.pricing.test_price_history import NOW, PRAGUE, prior_days


def sample(count=1):
    products = tuple(replace(product(i, name=f"Vrtačka {i}"), url=f"https://www.lidl.cz/p/tool/p{i}?a=1&b=2",
                             image_url="https://www.lidl.cz/assets/p.png") for i in range(1, count + 1))
    return DailyDiscountDigest(NOW.date(), NOW, products, "Úplný přehled")


def test_smtp_is_explicit_and_never_resends_on_failure():
    client = RecordingClient()
    channel = HomeAssistantDailyDiscountDigestChannel(client, "notify.test", html_enabled=True)
    channel.send(sample(206))
    assert len(client.calls) == 1
    domain, action, data = client.calls[0]
    assert (domain, action, data["entity_id"]) == ("smtp", "send_message", "notify.test")
    assert data["message"].endswith("Úplný přehled") and _DASHBOARD in data["message"]
    assert data["html"].count("<img ") == 15
    assert "15 z 206" in data["html"] and data["html"].count(_DASHBOARD) == 2
    assert "hassio_ingress/" not in data["html"]
    client.failure = HomeAssistantError("timeout")
    with pytest.raises(NotificationError):
        channel.send(sample())
    assert len(client.calls) == 2
    with pytest.raises(TypeError):
        HomeAssistantDailyDiscountDigestChannel(client, "notify.test", html_enabled=1)


def test_targets_first_and_no_false_freshness():
    d = sample(4)
    other, new, favorite, hit = d.products
    prefs = DigestWatchPreferences((WatchProductPreference(favorite.id, True),
                                    WatchProductPreference(hit.id, target_price=hit.current_price)))
    d = replace(d, watch_preferences=prefs, new_product_ids=(new.id,))
    assert "Cíl neověřen" in _render_html(d)
    evidence = tuple(PriceHistoryEngine(PRAGUE).assess(StateSnapshot(p, NOW),
                     prior_days() if p == other else (), NOW) for p in d.products)
    d = replace(d, price_assessments=evidence)
    html = _render_html(d)
    assert html.index(hit.name) < html.index(favorite.name) < html.index(new.name) < html.index(other.name)
    assert "Cíl dosažen" in html and "Oblíbené" in html and "Výborná cena" in html
    assert "Krátká historie" in html and "Obvyklá cena 100" in html
    stale = replace(evidence[-1], observed_at=NOW - timedelta(days=1), rating=PriceValueRating.UNVERIFIED)
    html = _render_html(replace(d, price_assessments=evidence[:-1]+(stale,)))
    assert "Cíl dosažen" not in html and "Cíl neověřen" in html and "Neověřená cena" in html


def test_empty_fallback_and_escaped_banner():
    d = sample(0)
    assert "žádné dostupné" in _render_html(d)
    fallback = DigestPromotionPolicy().fallback_digest(d)
    assert "bez banneru" in _render_html(fallback)
    promo = DailyPromotion("Akce <b> & další", "https://www.lidl.cz/a?a=1&b=2")
    html = _render_html(replace(d, promotion=promo))
    assert "&lt;b&gt; &amp; další" in html and "a=1&amp;b=2" in html
    assert "Lidl dnes" in _render_html(replace(d, promotion=DailyPromotion("Akce")))
    with pytest.raises(ValueError):
        replace(fallback, promotion=promo)


def test_future_observation_has_no_minimum_or_fresh_claim():
    d = sample()
    current = StateSnapshot(d.products[0], NOW + timedelta(minutes=5))
    assessment = PriceHistoryEngine(PRAGUE).assess(current, (), NOW)
    html = _render_html(replace(d, price_assessments=(assessment,)))
    assert "Neověřená cena" in html and "Min. za 90 dní" not in html


@pytest.mark.parametrize("url", [None, "javascript:alert(1)", "https://lidl.cz.evil.test/",
    "https://lidl.cz:bad/", "https://[broken", "https://user@lidl.cz/", 'https://lidl.cz/" x=', "https://lidl.cz/a b"])
def test_invalid_links_are_not_rendered(url):
    assert not _url(url)


def test_malicious_content_no_reference_and_missing_photos():
    d = sample()
    p = replace(d.products[0], name='<img src=x onerror="bad">', url="javascript:bad",
                image_url=None, original_price=None, current_price=Money(Decimal("1250.50"), Currency.EUR))
    html = _render_html(replace(d, products=(p,)))
    assert "javascript:" not in html and "<img" not in html and "&lt;img" in html
    assert "1 250,50 EUR" in html and "<s>" not in html
    huge = sample(20)
    products = tuple(replace(p, image_url="https://img.lidl.cz/" + "&" * 1400) for p in huge.products)
    html = _render_html(replace(huge, products=products))
    assert 0 < html.count("<img ") < 15 and len(html.encode()) < 85000 and html.endswith("</html>")


def test_app_composes_only_validated_html_flag():
    options = create_options(catalog_enabled=True, product_urls=[], daily_digest_enabled=True,
                             daily_digest_time="08:00", daily_digest_html=True)
    config = parse_homeassistant_options(options, Path("/data"))
    result = _compose_homeassistant(config, "token", lambda: NOW, uuid4)
    assert result.daily_digest_workflow._digest_channel._html_enabled is True
    with pytest.raises(ConfigurationError):
        parse_homeassistant_options(dict(options, daily_digest_html="false"), Path("/data"))


def test_direct_app_links_for_html_and_text():
    url = "https://ha.example.org:12345/app/01ee3f4f_price_watch"
    options = create_options(catalog_enabled=True, product_urls=[], daily_digest_enabled=True,
                             daily_digest_time="08:00", daily_digest_html=True, dashboard_url=url)
    config = parse_homeassistant_options(options, Path("/data"))
    result = _compose_homeassistant(config, "token", lambda: NOW, uuid4)
    assert result.dashboard.dashboard_url == url
    channel = result.daily_digest_workflow._digest_channel
    client = RecordingClient()
    channel._client = client
    channel.send(sample())
    channel.send_alert(sample(), "Cíl")
    for _, _, data in client.calls:
        assert data["html"].count(f'href="{url}"') == 2
        assert url in data["message"] and _DASHBOARD not in data["html"]
    for invalid in [True, url + "?token=private", "https://ha.example.org/api/hassio_ingress/secret",
                    url.replace("https:", "http:"), url.replace("ha.", "user@ha.")]:
        with pytest.raises(ConfigurationError):
            parse_homeassistant_options(dict(options, dashboard_url=invalid), Path("/data"))
