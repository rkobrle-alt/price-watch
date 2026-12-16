"""Exact monthly accounting for validated CZK receipt lines."""

from decimal import Decimal


def monthly_totals(entries: list[dict], budget: str | None) -> dict:
    """Include all spend but compare only purchases with a frozen baseline."""
    spent = comparable = baseline = Decimal(0)
    covered = 0
    for entry in entries:
        paid = Decimal(entry["paid"])
        spent += paid
        if entry["baseline"] is not None:
            baseline += Decimal(entry["baseline"])
            comparable += paid
            covered += 1
    saved = baseline - comparable
    return dict(spent=str(spent), budget=budget, covered=covered,
                remaining=None if budget is None else str(Decimal(budget) - spent),
                baseline=str(baseline) if covered else None,
                savings=str(saved) if covered else None,
                percent=str(round(saved * 100 / baseline, 1)) if baseline else None)
