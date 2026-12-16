"""Conservative Czech product-family matching for catalog comparisons."""

import re
from collections import defaultdict
from datetime import datetime, timedelta
from unicodedata import normalize

from core.state import StateSnapshot

_MODEL = re.compile(r"\bP[A-Z]{2,}(?:-[A-Z]+)?\s*(?=\d|[A-Z]\d\b)")
_VOLTAGE = re.compile(r"\b(12|18|20|24|36|40|48|60|80)\s*(?:v\b|[- ]?li\b)")
_PACK = re.compile(r"\b(?:\d+\s*x\s*)?\d+(?:[.,]\d+)?\s*(?:ah|diln\w*|ks|kusu|mm|cm|nm|w|ml|l|kg)\b")
_DRIVE = re.compile(r"\b(?:aku|akumulatorov[ayie]|elektrick[ayie]|benzinov[ayie]|pneumatick[ayie])\b")


def _profile(name):
    plain = "".join(c for c in normalize("NFKD", name) if not 768 <= ord(c) <= 879)
    plain = re.sub(r"\b(?:parkside|performance|limited edition|smart)\b|®", " ", plain, flags=re.I)
    if re.search(r"\s[/+]\s|\brozbalen\w*", plain, re.I):
        return None
    model = _MODEL.search(plain)
    text = plain.lower()
    family = text[:model.start()] if model else text
    family = re.split(r"\b(?:bez|vcetne) akumulator", family)[0]
    family = _PACK.sub(" ", _VOLTAGE.sub(" ", family))
    family = " ".join(re.findall(r"[a-z0-9]+", _DRIVE.sub(" ", family)))
    if len(family) < 4 or family in {"sada", "naradi", "prislusenstvi", "nahradni"}:
        return None
    power = _DRIVE.search(text)
    drive = power[0][:3] if power else ""
    volts = set(_VOLTAGE.findall(text))
    if drive == "aku" and model:
        # Only standalone platform numbers, never capacity or compound model numbers.
        volts.update(re.findall(r"^((?:12|20|40))(?=\s+[a-z]\d\b)", text[model.end():]))
    pack = tuple(re.sub(r"\s+", "", s).replace(",", ".") for s in _PACK.findall(text))
    battery = "bare" if "bez akumulator" in text else "kit" if "vcetne akumulator" in text or "ah" in "".join(pack) else ""
    return family, drive, volts, pack, battery


def alternatives(snapshots: tuple[StateSnapshot, ...], now: datetime) -> dict:
    """Rank current offers within a family without transferring prices across SKUs."""
    groups = defaultdict(list)
    result = {}
    for s in snapshots:
        profile = _profile(s.product.name)
        if profile and timedelta(0) <= now - s.timestamp <= timedelta(days=1):
            groups[profile[0], s.product.currency].append((s.product, profile))
    for group in groups.values():
        for source, (family, drive, volts, pack, battery) in group:
            ranked = []
            for other, (_, mode, voltage, specs, bundle) in group:
                if not other.availability or source.id == other.id or source.url == other.url:
                    continue
                if volts and voltage and volts != voltage:
                    continue
                reasons = []
                if drive != mode:
                    reasons.append("Odlišný nebo neuvedený pohon")
                if (drive == "aku" or "akumulator" in family or "nabijeck" in family or volts or voltage) and (not volts or not voltage):
                    reasons.append("Ověřte napětí")
                if battery != bundle:
                    reasons.append("Rozdíl v balení akumulátoru")
                if pack != specs:
                    reasons.append("Liší se parametry nebo velikost sady")
                if drive == "aku" and not battery and not bundle:
                    reasons.append("Ověřte obsah balení")
                price = other.current_price.amount
                difference = source.current_price.amount - price
                reason = " · ".join(reasons) or "Stejný typ podle názvu"
                if volts and volts == voltage:
                    reason += " · " + "/".join(sorted(volts)) + " V"
                key = str(other.id.value)
                row = dict(id=key, reason=reason, similar=bool(reasons),
                           difference=str(difference) if source.availability and not reasons else None)
                ranked.append((len(reasons), price, key, row))
            if ranked:
                result[source.id] = [row for *_, row in sorted(ranked)[:5]]
    return result
