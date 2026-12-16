"""Conservative model and bundle checks for retailer offers."""

import re
from datetime import timedelta
from decimal import Decimal
from unicodedata import normalize

_MODEL = re.compile(r"\b(p[a-z]{2,}(?:-[a-z]+)?)[ -]+(\d{1,5})(?:[ -]*(li))?[ -]+([a-z]\d{1,2})\b")
_CAPACITY = re.compile(r"\b(?:(\d+)\s*x\s*)?(\d+(?:[.,]\d+)?)\s*ah\b")


def _identity(title):
    text = "".join(c for c in normalize("NFKD", title.lower()) if not 768 <= ord(c) <= 879)
    text = re.sub(r"\b(?:parkside|performance|smart)\b|®", " ", text)
    codes = _MODEL.findall(text)
    if len(codes) != 1 or re.search(r"\b(?:sada|set|rozbalen\w*|pouzit\w*|repas\w*|nahradni|pro)\b|\s/\s", text):
        return None
    kind = _MODEL.split(text)[0]
    kind = _CAPACITY.sub(" ", re.sub(r"\b\d+\s*v\b", " ", kind))
    kind = " ".join(re.findall(r"[a-z0-9]+", kind))
    caps = tuple((n or "1", Decimal(v.replace(",", "."))) for n, v in _CAPACITY.findall(text))
    bare = "bez akumulator" in text
    charger = "nabijeck" in text
    return (kind, codes[0]), caps, bare, charger


def compare_stores(snapshots, offers, now):
    """Match the same Czech product and calculate gross item differences only."""
    indexed = {}
    for offer in offers:
        identity = _identity(offer["name"])
        if identity:
            indexed.setdefault(identity[0], []).append((offer, identity))
    result = {}
    for s in snapshots:
        p = s.product
        identity = _identity(p.name)
        if not identity or p.currency.value != "CZK" or not timedelta(0) <= now-s.timestamp < timedelta(days=1):
            continue
        key, caps, bare, charger = identity
        for offer, (_, other_caps, other_bare, other_charger) in indexed.get(key, ()):
            if ((caps and other_caps and caps != other_caps) or (bare and other_caps) or (other_bare and caps)):
                continue
            uncertain = ((caps, bare, charger) != (other_caps, other_bare, other_charger)
                         or ("aku " in key[0] and not bare))
            difference = None
            if not uncertain and p.availability and offer["available"]:
                difference = str(p.current_price.amount - Decimal(offer["price"]))
            result.setdefault(p.id, []).append(dict(**offer, difference=difference, uncertain=uncertain))
    return result
