# STORY-049 — Shopping

Implementation-ready. Export monthly_totals from core.shopping for validated
CZK entries. Dashboard GET and protected POST /shopping support listing,
quantities, monthly limits, recording a paid total and reversing a mistake.
Reject invalid dates, currencies, quantities, stale writes and amounts.
Preserve missing list items for removal. Show list cost and target prices,
suggest qualifying items within the remaining budget by priority and score.
Test reloads, missing history, overspend, partial coverage, reversals, month
boundaries, HTTP validation and responsive browser interactions.
