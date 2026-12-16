# ADR-0047 — Price outlook and seasonal evidence

Accepted for 2.3. Reuse the local daily closes filtered by ADR-0039.
Core attaches an immutable optional outlook to the existing assessment.
Use non-overlapping seven-day outcomes ending before today and a median
relative minimum including the starting price. Require four complete
windows in twelve weeks, a positive fresh price and recent coverage.
Report sample size and dispersion-based confidence, never a probability.
Rare drops can leave the median unchanged. Expose the observed count of
cheaper weeks and typical relative drop conditional on a decrease.
Track separate 10% falls and confirmed recoveries on contiguous dates.
Estimate timing only for regular repeated starts. Report weekday clusters
and calendar month medians separately from recurring annual evidence.
Require repeated cheap months relative to each well-covered year.

An external forecasting service would export price history. Interpolation
could create false promotions. Keep all estimates local and descriptive.
Do not change advice, alerts, scheduling, budget, retention or schema.
