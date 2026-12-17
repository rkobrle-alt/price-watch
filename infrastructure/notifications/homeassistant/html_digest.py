"""Email-safe presentation of an already selected and assessed daily digest."""

from html import escape
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from core.advice import recommend
from core.domain import Money, Product
from core.notifications import DailyDiscountDigest
from core.pricing import PriceHistoryAssessment, PriceValueRating as Rating
from core.watch import DigestWatchPolicy, DigestWatchPreferences, WatchTargetStatus as Target

_DASHBOARD = "https://my.home-assistant.io/redirect/supervisor_ingress/?addon=01ee3f4f_price_watch"
_RATINGS = {
    Rating.EXCELLENT: ("Výborná cena", "#145634", "#c7f688"),
    Rating.GOOD: ("Výhodná cena", "#125438", "#d9f4e3"),
    Rating.LOWER: ("Pod obvyklou cenou", "#135573", "#dff2ff"),
    Rating.NORMAL: ("Obvyklá cena", "#394963", "#e7edf5"),
    Rating.ABOVE_USUAL: ("Nad obvyklou cenou", "#8d3616", "#ffe4d3"),
    Rating.INSUFFICIENT_HISTORY: ("Krátká historie", "#515964", "#eceff2"),
    Rating.UNVERIFIED: ("Neověřená cena", "#764709", "#ffedc4"),
}
_TARGETS = {
    Target.REACHED: "Cíl dosažen",
    Target.WAITING: "Čekáme na pokles",
    Target.CURRENCY_MISMATCH: "Jiná měna",
    Target.UNVERIFIED: "Cíl neověřen",
}
_TABLE = 'role="presentation" width="100%" border="0" cellpadding="0" cellspacing="0"'


def _url(value: str | None, *, photo: bool = False) -> str:
    if not value or len(value) > 1600 or any(c.isspace() or c in '\\<>"' for c in value):
        return ""
    try:
        parts = urlsplit(value)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.port not in (None, 443)
                or not (photo or parts.hostname in ("lidl.cz", "www.lidl.cz"))):
            return ""
    except ValueError:
        return ""
    return escape(value, quote=True)


def _money(price: Money) -> str:
    amount = f"{price.amount:,.2f}".removesuffix(".00").replace(",", " ").replace(".", ",")
    unit = "Kč" if price.currency.value == "CZK" else price.currency.value
    return f"{amount} {unit}"


def _card(product: Product, evidence: PriceHistoryAssessment | None,
          policy: DigestWatchPolicy, digest: DailyDiscountDigest) -> str:
    name = escape(product.name[:200])
    link = _url(product.url)
    photo = _url(product.image_url, photo=True)
    label, ink, background = _RATINGS[evidence.rating if evidence else Rating.UNVERIFIED]
    visual = (f'<img src="{photo}" alt="{name}" width="124" style="width:100%;max-width:124px;height:auto;display:block;border:0">'
              if photo else '<b style="color:#557368;font-size:12px">PARKSIDE</b>')
    if link:
        visual = f'<a href="{link}">{visual}</a>'
        name = f'<a style="color:#133e34;text-decoration:none" href="{link}">{name}</a>'
    tags = []
    rule = policy.preference(product)
    if rule and rule.target_price:
        status = policy.target_status(product, evidence.observed_at, digest.created_at) if evidence else Target.UNVERIFIED
        tags.append(f"{_TARGETS[status]} · {_money(rule.target_price)}")
    if rule and rule.favorite:
        tags.append("Oblíbené")
    if product.id in digest.new_product_ids:
        tags.append("Nově ve slevě")
    extra = " · ".join(tags)
    reference = ""
    if product.original_price and product.discount_percent.value > 0:
        percent = f"{product.discount_percent.value:.1f}".removesuffix(".0").replace(".", ",")
        reference = f' <span style="font-size:14px;color:#58695f"><s>{_money(product.original_price)}</s> &nbsp;−{percent} %</span>'
    tip = recommend(evidence)
    points = "" if tip.score is None else f"{tip.score}/100 · "
    accent = "#176044" if (tip.score or 0) >= 75 else "#43516e"
    detail = []
    if evidence:
        if evidence.usual_price:
            detail.append("Obvyklá cena " + _money(evidence.usual_price))
        if evidence.minimum_90:
            detail.append("Min. za 90 dní " + _money(evidence.minimum_90))
        observed = evidence.observed_at.astimezone(ZoneInfo("Europe/Prague"))
        detail.append(f"Poslední kontrola {observed:%d. %m. %H:%M}")
        outlook = evidence.outlook
        if outlook and outlook.low is not None:
            low = _money(Money(outlook.low, product.currency))
            detail.append(f"Odhad minima do 7 dní včetně dneška {low} (jistota {outlook.confidence})")
            detail.append(f"Pokles v {outlook.cheaper_weeks} z {outlook.weeks} minulých týdnů")
        if outlook and outlook.window:
            first, last = outlook.window
            detail.append(f"Možné zlevnění {first:%d. %m. %Y} – {last:%d. %m. %Y}")
    shop = f'<a href="{link}" style="color:#13604a;font-weight:bold">Zobrazit na Lidl.cz →</a>' if link else ""
    return f"""
    <tr><td style="padding:0 0 14px">
    <table {_TABLE} style="background:#fff;border:1px solid #dfe7df;border-radius:16px;table-layout:fixed">
    <tr><td width="27%" align="center" valign="middle" style="padding:12px 4px">{visual}</td>
    <td style="padding:18px 12px;overflow-wrap:anywhere">
    <span style="display:inline-block;background:{background};color:{ink};font-size:12px;font-weight:bold;padding:5px 9px;border-radius:7px">{label}</span>
    <div style="font-size:13px;font-weight:bold;color:#176044;margin-top:6px">{extra}</div>
    <div style="font-size:17px;font-weight:bold;line-height:1.3;margin:7px 0">{name}</div>
    <div style="font-size:23px;font-weight:bold;color:#153e33">{_money(product.current_price)}{reference}</div>
    <div style="font-size:13px;line-height:1.55;color:#52675f;margin:6px 0 10px">{' · '.join(detail)}</div>
    <div style="background:#f0f5f3;border-left:4px solid {accent};padding:10px;margin-bottom:12px;font-size:13px">
    <b style="color:{accent};font-size:15px">{points}{tip.action}</b><br>{tip.reason}</div>
    {shop}</td></tr></table></td></tr>"""


def _render_html(digest: DailyDiscountDigest, heading: str = "", dashboard: str = _DASHBOARD) -> str:
    policy = DigestWatchPolicy(digest.watch_preferences or DigestWatchPreferences())
    by_id = {a.product_id: a for a in digest.price_assessments}
    new = set(digest.new_product_ids)

    def priority(p: Product) -> int:
        evidence = by_id.get(p.id)
        if evidence and policy.target_status(p, evidence.observed_at, digest.created_at) is Target.REACHED:
            return 0
        if policy.is_watched(p):
            return 1
        return 2 if p.id in new else 3

    ordered = sorted(digest.products, key=lambda p: (
        priority(p), -(recommend(by_id.get(p.id)).score or 0),
    ))
    cards = []
    size = 0
    for p in ordered[:15]:
        card = _card(p, by_id.get(p.id), policy, digest)
        size += len(card.encode("utf8"))
        if size > 74000:
            break
        cards.append(card)
    total = len(ordered)
    promotion = ""
    if digest.promotion:
        text = escape(digest.promotion.text[:500])
        href = _url(digest.promotion.url)
        promotion = f'<a style="color:#15523d" href="{href}">{text}</a>' if href else text
    elif digest.promotion_missing:
        promotion = "Dnešní akci Lidlu se nepodařilo ověřit. Přehled proto posíláme bez banneru."
    if promotion:
        promotion = f'<tr><td style="padding:15px;background:#fff2c4;border-radius:12px"><b>Lidl dnes</b><br>{promotion}</td></tr>'
    count = f"Zobrazeno {len(cards)} z {total} nabídek · Nově ve slevě {len(new)}"
    if not total:
        count = "Dnes žádné dostupné nabídky neodpovídají výběru."
    if heading:
        count = f"Zobrazeno {len(cards)} z {total} nabídek · Právě zjištěno"
    return f"""<!doctype html><html lang="cs"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>Price Watch</title></head>
    <body style="margin:0;background:#f1f5f1;color:#173b33;font:15px/1.45 Arial,sans-serif">
    <table {_TABLE} bgcolor="#f1f5f1"><tr><td align="center" style="padding:14px 8px">
    <table {_TABLE} align="center" style="max-width:640px;text-align:left">
    <tr><td bgcolor="#123d34" style="padding:24px;border-radius:18px;color:#fff">
    <div style="color:#c1f57b;font-size:13px;font-weight:bold;letter-spacing:1px">PRICE WATCH &nbsp; / &nbsp; {digest.calendar_date:%d. %m. %Y}</div>
    <h1 style="font-size:27px;line-height:1.2;margin:14px 0 8px">{escape(heading) or 'Parkside · Co se dnes vyplatí'}</h1>
    <p style="font-size:14px;color:#dcf1de">Skóre ze 100 bodů zohledňuje úsporu oproti obvyklé ceně, minimum a četnost nízkých cen.</p>
    <div>{count}</div>
    <a href="{escape(dashboard)}" style="display:inline-block;margin-top:18px;background:#c1f57b;color:#153e33;text-decoration:none;font-weight:bold;padding:12px 17px;border-radius:10px">Otevřít dashboard →</a></td></tr>
    <tr><td height="14"></td></tr>{promotion}<tr><td height="12"></td></tr>
    {''.join(cards)}
    <tr><td align="center" style="padding:16px 10px"><a href="{escape(dashboard)}" style="font-size:16px;color:#145b44;font-weight:bold">Celý katalog a cenové grafy →</a>
    <p style="font-size:12px;color:#52675f">Sleva vychází z referenční ceny. Hodnocení porovnává cenu s historií dostupných pozorování.
    Časy kontrol jsou v pražském čase. Ceny a dostupnost se mohou změnit.</p></td></tr>
    </table></td></tr></table></body></html>"""
