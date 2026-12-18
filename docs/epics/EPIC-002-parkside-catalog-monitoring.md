# EPIC-002: Parkside Catalog Monitoring

STORY-064 adds automatic mail receipt intake for review.

STORY-063 adds receipt learning, asset tracking, power platforms, reports and sensors.

## Goal

Automatically discover and monitor the complete Parkside and Parkside
Performance offer on Lidl Czech Republic.

The monitored scope includes power, cordless and hand tools, garden tools and
equipment, batteries, chargers, work and consumable accessories and spare
parts represented in the Lidl product catalog.

## User Outcome

The operator does not maintain individual Lidl product URLs. Price Watch
discovers new products, retains their price and availability history and can
send an email when a product becomes at least 20 percent cheaper. An optional
daily digest summarizes currently discounted available products. Catalog
installations may disable individual alerts and use only that daily digest.

## Architecture Constraints

- discovery uses only the robots-advertised Lidl product sitemap
- search and pagination crawling remain prohibited
- Lidl product pages remain authoritative for brand and product data
- Core remains deterministic and independent of HTTP, persistence and Home
  Assistant
- catalog, history and delivery side effects belong to Infrastructure
- Applications own discovery, refresh and digest orchestration
- existing explicit-URL CLI and Home Assistant configuration remain backward
  compatible until an intentional migration is approved

## Delivery Sequence

1. sitemap-based Parkside catalog discovery
2. durable catalog membership and observation history
3. bounded, serial catalog refresh workflow with immediate processing of new
   references
4. 20-percent alert reference and delivery deduplication
5. optional calendar-based daily digest
6. Home Assistant catalog health and summary representations
7. dashboard-ready operational overview and diagnostics
8. digest-only notification policy
9. non-destructive observation storage diagnostics
10. manual backup-protected observation retention
11. optional Home Assistant retention preview
12. explicit backup-protected Home Assistant retention command
13. managed Home Assistant repository distribution with state-preserving
    migration
14. graceful managed-App shutdown and restart acceptance
15. current Lidl marketing promotion in the daily digest
16. durable operational health, incident and recovery diagnostics
17. newly qualifying product distinction in the daily digest
18. stable 1.x compatibility and release integrity
19. quiet weekly operational error reporting

Each step requires its own accepted ADR when it introduces a new persistence,
workflow, rule or scheduling contract.

ADR-0016 and STORY-015 define and implement step 1. ADR-0017 and STORY-016
define step 2 using durable catalog membership and exact SQLite observation
history while leaving workflow composition unchanged. ADR-0018 and STORY-017
define step 3 using durable refresh-attempt ordering, bounded Application
orchestration and an opt-in Home Assistant catalog mode.
ADR-0019 and STORY-018 define step 4 using original-price then historical-high
reference selection and durable logical-price reservations.
ADR-0020 and STORY-019 define step 5 using latest persisted product states,
Europe/Prague calendar eligibility and one durable reservation per local date.
ADR-0021 and STORY-020 define step 6 using durable provider-neutral catalog
statistics and one aggregate Home Assistant catalog-health representation.
ADR-0022 and STORY-021 define step 7 by projecting the already computed
catalog outcome into backward-compatible native Home Assistant overview
states without changing Core or persistence.
ADR-0023 and STORY-022 define step 8 as a Home Assistant composition option
which can suppress all individual rules while retaining the daily digest.
ADR-0024 and STORY-023 define step 9 as read-only observation growth and
storage-health publication without approving retention or deletion.
ADR-0025 and STORY-024 define step 10 as explicit CLI-only retention which
preserves current state and historical-high price references, requires a
pre-deletion backup and is never scheduled by Home Assistant.
ADR-0026 and STORY-025 define step 11 as an opt-in read-only projection of a
selected retention window in Home Assistant while retaining CLI-only apply.
ADR-0027 and STORY-026 define step 12 as a one-shot Supervisor-stdin command
which replans, rejects stale confirmation and serializes backup-protected apply
with normal monitoring.
ADR-0028 and STORY-027 define step 13 as an explicit checksummed hand-off from
the local App identity to the GitHub-repository identity before its first
monitoring cycle.
ADR-0029 and STORY-028 define step 14 as process-edge `SIGTERM` handling with a
successful exit and an explicit check that restart preserves durable state.
ADR-0030 and STORY-029 define step 15 as a provider-neutral current promotion
lookup composed into the existing daily email with non-fatal cycle retries.
ADR-0031 and STORY-030 define step 16 as durable provider-neutral health
transitions, classified provider failures, low-noise incident/recovery
notification and restart-safe daily-digest diagnostics.
ADR-0032 and STORY-031 define step 17 as a durable comparison between the
current qualifying set and the preceding retained daily-digest baseline.
ADR-0033 and STORY-032 define step 18 as the stable compatibility surface and
automated release gates without changing runtime behavior.
ADR-0034 and STORY-033 define step 19 as optional durable weekly error
aggregation and delivery independent from real-time health diagnostics.

## Discount Semantics

The target policy is a current price at most 80 percent of its reference
price. ADR-0019 defines the durable order as the reliable current original
price when available, otherwise the highest prior same-currency observed
price.

The same logical product price and currency must not generate repeated alert
emails during normal operation. ADR-0019 documents the unavoidable crash
boundary between durable reservation and Home Assistant delivery.

## Done When

- newly published Parkside products are discovered without configured URLs
- every accepted product retains durable price and availability observations
- catalog refresh remains bounded and does not use prohibited endpoints
- a qualifying 20-percent price reduction produces one actionable email
- unchanged prices do not repeat that email
- the daily digest can be enabled or disabled and uses Europe/Prague calendar
  time
- Home Assistant reports catalog health and useful aggregate counts
- Home Assistant can display qualifying discounts, current errors and the
  latest completed check directly on a dashboard
- catalog email delivery can be configured as one daily digest without
  individual product messages
- observation growth and SQLite health are visible without modifying history
- historical growth can be reduced manually without changing current state or
  the durable historical-high discount reference
- a selected retention window can be assessed in Home Assistant without
  enabling destructive maintenance there
- a reviewed current plan can be applied from an explicit Home Assistant
  action without enabling scheduled or restart-triggered deletion
- future App versions can be installed and updated from the managed repository
  without discarding catalog history or reservation state
- a Supervisor-requested stop exits successfully and a restart resumes from
  the same durable catalog and reservation state
- the daily email includes the current global Lidl marketing message and link
  when Lidl publishes one
- sustained provider failures and their recovery are reported once while
  transient errors remain visible without email noise
- the last successful daily-digest delivery remains visible after App restart
- newly qualifying and returning discounts are visually separated in the
  daily email without adding another message
- version 1.0 protects the established Python, CLI, Home Assistant and durable
  data contracts while retaining the verified monitoring behavior
- immediate service email can be disabled while one non-empty preceding-week
  error summary remains durable and restart-safe
- the daily digest prioritizes bounded rechecks of stale qualifying offers and
  honestly reports successful observation times and unverified prices (ADR-0035)
# Maintenance extension

STORY-040 and ADR-0036 distinguish missing product pages from transient
refresh failures in the daily digest without retiring catalog history.

## v1.3.0 — Monitoring efficiency

ADR-0037 / STORY-041: daily retention-preview cadence, durable missing-page
retry scheduling and partial-versus-full failure diagnostics. Schema 8 retains
history and notification reservations.

## v1.4.0 — Reliable daily delivery

ADR-0038 / STORY-042: recover preparation, distinguish HA acceptance from
uncertainty, and bound banner delays. Preserve history and legacy reservations
through schema 9; do not automatically resend uncertain handoffs.

## v1.5.0 — Observed price history and value

ADR-0039 / STORY-043: 30/90-day observed minima, daily-median usual price,
coverage and conservative value ratings in the daily digest. Read existing
history without migration or additional network requests.

## v1.6.0 — Personal daily watch

ADR-0040 / STORY-044 adds favorites, target prices, name-derived category filters
and hiding through native HA settings. Hidden choices override watches, current
same-currency observations are required for target hits, and the existing daily
email and price-history evidence are retained. No history is deleted.

## v1.7.0 — Interactive catalog

ADR-0041 / STORY-045 adds a shared Ingress dashboard, filters, price charts,
daily decreases and live edits to daily watch preferences.

## v1.8.0 — HTML email

ADR-0042 / STORY-046 preserves a single daily dispatch with an optional rich
SMTP presentation and a complete plain-text alternative.

## v1.9.0 — Smart alerts

ADR-0043 / STORY-047 adds priority target checks and deduplicated price events.

## v2.0.0 — Buying advice

ADR-0044 / STORY-048 ranks fresh deals against observed daily closes.

## v2.1.0 — Shopping

ADR-0045 / STORY-049 connects historical prices to actual purchases.

## v2.2.0 — Mobile alerts

ADR-0046 / STORY-050 delivers smart events to Companion with product actions.

## v2.3.0 — Forecasts and seasonality

ADR-0047 / STORY-051 distinguishes observed trends from repeated seasonality.

## v2.4.0 — Diagnostics and recovery

ADR-0048 / STORY-052 exposes operational evidence and retry outcomes.

STORY-053 aligns current offers with the external IDs used by discovery.

STORY-054 combines evidence-based shopping advice and database care.

STORY-055 distinguishes first discoveries, future campaigns and active offers.

STORY-056 identifies alternative products without changing SKU history.

STORY-057 compares the same model across stores.

STORY-058 adds explainable personal shopping recommendations.

STORY-059 combines targets, store prices and spending into a daily plan.

STORY-060 adds purchase timing and total acquisition estimates.

STORY-061 expands price comparison to two additional Czech retailers.

STORY-062 imports receipts into the shared shopping ledger.
