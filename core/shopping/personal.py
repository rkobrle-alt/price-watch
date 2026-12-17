"""Deterministic suggestions derived solely from completed local purchases."""

import re
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from unicodedata import normalize

from core.watch import DigestWatchPolicy

# Each topic has a tool vocabulary and a companion vocabulary.
_TOPICS = (
    ("vrtání a šroubování", r"vrtac|vrtack|sroubov|utahova", r"vrtak|bit[uy]\b|nastavc|hlavic"),
    ("broušení", r"brusk|brusnych|brouseni", r"brusn|smirk|lamelov"),
    ("řezání", r"pil[ay]\b|pilk|rezack", r"pilov|rezn"),
    ("zahradu", r"sekack|zahrad|kere|vetv|krovin|travnik", r"strun|zavlaz|hrab|lopat"),
    ("úklid", r"vysavac|tepovac|cistic", r"filtr|sack|hubic|cistic"),
    ("dílnu", r"naradi|klest|kladiv|dilensk|klic[ue]", r"organizer|kufr|drzak|ulozn"),
    ("pracovní oblečení", r"pracovni|kalhot|monterk|bunda", r"rukavic|ochrann|pracovni"),
    ("měření", r"meric|multimetr|vodovah|meridl", r"metr|uhelni|prav[ií]tk"),
    ("malování", r"malir|nater|barv", r"stet[cak]|vale[cč]|maskovac"),
    ("svařování", r"svarec|svarov", r"elektrod|svarovac"),
)


def _clean(name):
    return "".join(c for c in normalize("NFKD", name.lower()) if not 768 <= ord(c) <= 879)


def _models(name):
    return {re.sub(r"[ -]", "", m) for m in
            re.findall(r"\bp[a-z]{2,}[ -]+\d{1,5}(?:[ -]*li)?[ -]+[a-z]\d{1,2}\b", name)}


def _topics(text):
    return {label: bool(re.search(r"\b(?:" + companion + ")", text))
            for label, tool, companion in _TOPICS if re.search(r"\b(?:" + tool + "|" + companion + ")", text)}


def personal_picks(snapshots, policy: DigestWatchPolicy, ledger, now):
    """Return at most ten distinct in-budget choices, with no tracking state."""
    today = date.fromisoformat(ledger["today"])
    remaining = ledger["totals"][ledger["today"][:7]]["remaining"]
    weights = Counter()
    bought = set()
    names = set()
    models = set()
    for entry in ledger["entries"]:
        age = (today - date.fromisoformat(entry["day"])).days
        if not 0 <= age < 180:
            continue
        bought.add(entry["id"])
        name = _clean(entry["name"])
        names.add(name)
        models.update(_models(name))
        for label in _topics(name):
            weights[label] += 3 if age < 30 else 2 if age < 90 else 1

    ranked = []
    included = policy.preferences.included_categories
    for s in snapshots:
        p = s.product
        key = str(p.id.value)
        rule = policy.preference(p)
        price = p.current_price.amount
        if (not p.availability or p.currency.value != "CZK" or key in bought
                or (rule and rule.hidden) or not timedelta(0) <= now-s.timestamp < timedelta(days=1)
                or (remaining is not None and price > Decimal(remaining))
                or (included and not set(policy.categories(p)).intersection(included))):
            continue
        name = _clean(p.name)
        if name in names or models.intersection(_models(name)) or "rozbaleno" in name:
            continue
        topics = _topics(name)
        matches = [(weights[label] + int(companion), label) for label, companion in topics.items()
                   if weights[label]]
        if not matches and weights:
            continue
        strength, topic = max(matches, default=(0, ""))
        if not strength and p.discount_percent.value <= 0:
            continue
        reason = "Podle nákupů · " + topic if topic else "Obecný výběr podle slevy"
        ranked.append((-strength, -p.discount_percent.value, price, key, name, reason))

    picks = {}
    seen = set()
    for _, _, _, key, name, reason in sorted(ranked):
        if name not in seen:
            picks[key] = reason
            seen.add(name)
        if len(picks) == 10:
            break
    return dict(picks=picks, personal=bool(weights), remaining=remaining)
