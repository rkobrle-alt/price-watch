# ADR-0043 — Smart price alerts

Accepted for 1.9. Add opt-in smart_alerts_enabled and integer
exceptional_discount_percent (1–100, default 40) for catalog monitoring.
Use the same HA destination and HTML mode. The shared batch adapter evaluates
only successful persisted observations, including digest refreshes. An alert
is immediate on detection. Reserve up to one fifth of regular slots for
oldest-attempt target links, keeping room for normal rotation and respecting
missing-page delays. A one-item batch retains the original rotation.

Core decides on fresh available same-currency targets at or below the limit.
A new target already satisfied alerts on its next check. Exceptional discounts
require a real price decline against the preceding comparable observation,
the configured reference threshold and the existing excellent rating. Never
replay static discounts. Apply category selection to ordinary deals and
always respect hiding. A price above target or an exit from the discount band
rearms the corresponding event. Unavailability alone does not rearm it.

Use a separate atomic /data/smart-alerts.json ledger under the existing single
writer. Persist claims before dispatch. Retry definite rejections on a new
qualifying observation, never replay ambiguous handoffs. Combine both reasons
and group simultaneous offers. Independent daily reservations, individual
rules, schema 9 and history remain intact. Log failures without stopping
monitoring. A new scheduler or separate mail credentials would add needless
traffic and duplicate delivery paths.
