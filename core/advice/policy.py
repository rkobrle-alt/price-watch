"""Compare a price with daily closes without trusting advertised markdowns."""

from dataclasses import dataclass
from decimal import Decimal

from core.pricing import PriceHistoryAssessment, PriceValueRating


@dataclass(frozen=True, slots=True)
class Advice:
    """Explain a score or the evidence missing for a recommendation."""

    score: int | None
    action: str
    reason: str


def recommend(history: PriceHistoryAssessment | None) -> Advice:
    """Score only verified observations with a meaningful daily median."""
    if history is None or history.rating is PriceValueRating.UNVERIFIED:
        return Advice(None, "Bez hodnocení", "Chybí ověřená cena z poslední hodiny.")
    if history.prior_days < 7:
        return Advice(None, "Krátká historie", "Potřebujeme alespoň 7 předchozích dní s cenou.")
    saving = history.saving_vs_usual_percent
    if saving is None:
        return Advice(None, "Bez hodnocení", "Chybí srovnatelná obvyklá cena.")
    points = 40 + min(Decimal(40), 2 * saving)
    if saving == 0:
        detail = "Cena odpovídá obvyklé ceně."
    else:
        direction = "pod obvyklou cenou" if saving > 0 else "nad obvyklou cenou"
        detail = f"{abs(saving):.1f} % {direction}.".replace(".", ",", 1)
    if saving > 0:
        if history.current_price == history.minimum_90:
            points += 10
            detail += " Na pozorovaném minimu za 90 dní."
        count = history.days_at_or_below
        if count is not None:
            points += Decimal(10) * (history.prior_days - count) / history.prior_days
            detail += f" Stejně levně či levněji v {count} z {history.prior_days} dní."
    score = max(0, round(points))
    action = next(label for floor, label in (
        (90, "Koupit nyní"), (75, "Velmi výhodná nabídka"), (50, "Dobrá cena"),
        (25, "Doporučuji počkat"), (0, "Nevýhodná nabídka"),
    ) if score >= floor)
    return Advice(score, action, detail)
