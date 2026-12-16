# ADR-0045 — Shopping and recorded savings

Accepted for 2.1. Extend the shared Ingress dashboard under ADR-0041.
Keep an independent atomic shopping.json beside the catalog in /data.
Browser storage would fragment purchases across devices. A schema migration
would couple private receipts to catalog maintenance. Serialize edits with
a lock and reject stale revisions including retries after lost responses.
Keep personal data out of email, sensors and logs. Existing watch edits,
alerts and schema 9 remain independent.

Use CZK, whole quantities and Prague calendar months. Each month has an
optional limit. Freeze actual line total, quantity, name, day and comparable
median at purchase entry. Derive the median from retained prior closes in
the 90-day window ending on the purchase date. Require seven prior days.
Report missing evidence separately and retain negative savings.
