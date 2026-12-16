# ADR-0048 — Bounded recovery and diagnostic evidence

Accepted for 2.4. Keep ADR-0031 health and ADR-0038 delivery contracts.
Retain the typed missing page policy of ADR-0037. Give transient failures
two earlier opportunities after 5 and 20 minutes within regular rotation.
Never issue an extra request for a successful product, bypass missing-page
delays, manufacture prices or replay an uncertain notification.
Store retry times and compact cycle history atomically apart from schema 9.
Surface a new aggregate sensor and read-only Ingress report. Derive warnings
from abnormal discovery loss and clusters of parse errors. Retry discovery
after 15 then 60 minutes. Preserve the last healthy size on anomalies.
Compare photo metadata for all visible offers and check actual loading in
the browser, avoiding server downloads from arbitrary catalog links.

Before upgrading an old SQLite schema, make a consistent checked backup
with SQLite backup API. A failed backup prevents migration. Never restore
over live state automatically. No deletion, credential or port changes.
