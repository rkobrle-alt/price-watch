# Price Watch Platform

## 3.5 · Účtenky z e-mailu

[Import EML a volitelné načítání přes IMAP](homeassistant/price_watch/DOCS.md).

## 3.4 · Domácí inventář

[Návod pro účtenky, záruky, příslušenství, měsíční report a senzory](homeassistant/price_watch/DOCS.md).

## Účtenky od verze 3.3

V části **Moje nákupy** lze vyfotit účtenku a po kontrole zapsat celý nákup. [Návod pro Home Assistant](homeassistant/price_watch/DOCS.md).

Version 3.2 compares Lidl.cz, Hometrio, Říše snů and Nejlevnější Zboží
with independent source checks, store filters and per-order shipping.

Version 3.1 adds purchase timing, delivery fees, historical discount alerts,
equipment tracking and monthly and annual savings. See the [Czech guide](homeassistant/price_watch/DOCS.md).

The [personal shopping assistant](homeassistant/price_watch/DOCS.md) plans purchases
using price targets, comparable store offers and the remaining monthly budget.

Version 2.9 adds [purchase-based suggestions](homeassistant/price_watch/DOCS.md)
to the dashboard and weekly mail.

Version 2.8 adds [cross-shop price comparisons](homeassistant/price_watch/DOCS.md)
for matching Parkside models from Lidl.cz and Hometrio.

Version 2.7 adds [similar products and alternative offers](homeassistant/price_watch/DOCS.md)
with match explanations and price comparisons in the dashboard.

Version 2.6 highlights [new products and upcoming store campaigns](homeassistant/price_watch/DOCS.md)
and adds product photos to weekly HTML reports.

Version 2.5 adds [shopping insights](homeassistant/price_watch/DOCS.md),
stock and record watches, weekly shopping mail and verified SQLite care.

Version 2.4 adds [diagnostics and recovery](homeassistant/price_watch/DOCS.md)
with bounded retries, catalog anomaly notices and checked migration backups.

Version 2.3 adds a [seven-day price outlook and seasonality](homeassistant/price_watch/DOCS.md)
based on observed daily closes.

Version 2.2 adds [Companion push notifications](homeassistant/price_watch/DOCS.md)
with product links and one-use watch and hide actions.

Version 2.1 adds an installation-wide shopping list, monthly CZK budgets
and savings based on recorded payments. See the [guide](homeassistant/price_watch/DOCS.md).

Version 2.0 ranks fresh deals by observed savings, rarity and price lows.
See the [buying advice guide](homeassistant/price_watch/DOCS.md).

Version 1.9 adds [smart alerts](homeassistant/price_watch/DOCS.md#chytrá-upozornění-v19)
for target prices and exceptional discounts verified against price history.

Version 1.8 adds optional [HTML daily email](homeassistant/price_watch/DOCS.md#html-e-mail-v18)
for Home Assistant SMTP entities, with a complete text alternative.

Version 1.7 adds an interactive Home Assistant Ingress dashboard in catalog mode.
See the [dashboard guide](homeassistant/price_watch/DOCS.md#dashboard-v17).

Price Watch monitors products, compares their durable previous state, evaluates
price and availability rules and delivers notifications.

The platform follows Clean Architecture. Core remains independent of providers,
persistence, notification delivery, CLI and Home Assistant.

Home Assistant v1.6 supports favorites, target prices, category filters and hidden
offers in the existing daily email. Configure these in the Price Watch App's
Configuration tab, then save and restart. See the [personal-watch guide](homeassistant/price_watch/DOCS.md#osobní-hlídání-v16).

## Command-Line Usage

Show the version:

```text
python -m applications.cli version
```

Run one Lidl Parkside synchronization cycle:

```text
python -m applications.cli sync \
    --state-file data/price-watch-state.json \
    --url https://www.lidl.cz/example-product/p100000000
```

Monitor more products by repeating `--url`.

Optional price thresholds:

```text
--price-drop-percentage 10
--price-drop-amount 500.00
```

The first observation establishes the baseline. A later run uses the JSON
state file to detect a price decrease or an unavailable-to-available
transition.

Run the same workflow repeatedly, with the first cycle starting immediately:

```text
python -m applications.cli watch \
    --state-file data/price-watch-state.json \
    --url https://www.lidl.cz/example-product/p100000000 \
    --interval-seconds 300
```

Use `--max-cycles` for a finite run. Otherwise `watch` continues until Ctrl+C.

The same settings may be stored in a strict TOML file:

```toml
schema_version = 1

[provider.lidl]
product_urls = ["https://www.lidl.cz/example-product/p100000000"]
timeout_seconds = 10

[state]
file = "data/price-watch-state.json"

[rules.price_drop]
percentage = "10.00"

[scheduler]
interval_seconds = 300
```

Run it with `python -m applications.cli watch --config price-watch.toml`.
Relative state paths are interpreted from the configuration file directory.

Preview manual retention for a catalog SQLite database:

```text
python -m applications.cli maintenance \
    --database-file data/catalog.sqlite3 \
    --retention-days 90
```

Planning is read-only. Applying retention additionally requires both
`--apply` and a distinct, non-existing `--backup-file`. The backup contains the
complete pre-deletion database. Retention preserves recent observations, the
latest state of every product and every product/currency historical-high price.
Stop any process writing the database before applying maintenance.

Price Watch is also packaged as a Home Assistant App. Its catalog mode
automatically discovers Parkside candidates from the published Lidl sitemap
and refreshes a durable, bounded product batch every cycle. Catalog membership,
refresh order and exact observations are retained in SQLite. Existing App
option documents without `catalog_enabled` keep explicit URL monitoring and
JSON state. Actionable messages are delegated to an existing notify entity,
including the SMTP-backed `notify.gmail_parkside_kobrle_fomei_com`; Price Watch
stores neither its Supervisor token nor SMTP credentials. Completed cycles also
publish Home Assistant status and monetary product sensor states. The CLI
continues to use explicit URLs and console delivery.

Catalog installations additionally publish one aggregate catalog-health state
with retained, observed, available and qualifying-discount counts plus durable
last discovery and refresh-attempt times.

They also publish dashboard-ready states for the current qualifying-discount
count, current catalog/provider error count and latest completed check time.
The existing aggregate health state remains `ok` or `degraded`.

Catalog mode uses a 20-percent default alert threshold. A provider original
price is preferred as the reference; otherwise the highest prior
same-currency observation is used. Durable SQLite reservations prevent an
unchanged qualifying product price from repeatedly sending email.

New Home Assistant installations also enable one daily Parkside discount
digest at 08:00 Europe/Prague. It summarizes the latest available products
meeting the configured percentage, including an explicit empty result. A
durable local-date reservation prevents repeated daily email after later
cycles or App restart. Existing option documents remain opted out until
`daily_digest_enabled` is added.

The digest also includes the current yellow Lidl Czech Republic daily offer
and its validated Lidl link. A temporary retrieval or parsing failure delays
the digest for retry on a later monitoring cycle, while product monitoring
continues normally.

From version 0.31.0, the same daily email separates products newly entering
the qualifying discount set from discounts retained from the preceding
delivered baseline. The first digest after upgrade establishes that durable
baseline without marking every existing discount as new. A product which
leaves the set and later returns is highlighted as new again.

Catalog mode durably distinguishes a transient problem from a sustained
three-cycle incident. Home Assistant receives separate health and daily-digest
diagnostic sensors. From version 1.1.0, new packaged installations keep those
real-time diagnostics but replace immediate incident and recovery emails with
one Czech summary of the preceding Monday-to-Sunday week. It is eligible each
Monday from 08:00 Europe/Prague, is sent only when failures occurred and is
reserved durably against duplicates. Existing option documents retain the
previous immediate-email behavior unless the new policies are configured.

Version 1.1.1 retries one prematurely terminated Lidl HTTP response and then
reports a repeated failure through the existing provider or catalog boundary,
so a transient incomplete response cannot terminate the Home Assistant App.

New packaged installations disable individual product notifications and send
qualifying discounts together in that one daily digest. Existing option
documents retain individual alerts unless
`individual_notifications_enabled: false` is configured. Monitoring, history
and dashboard states continue in either mode.

Version 1.2.0 prepares the daily catalog digest by rechecking up to 200
qualifying offers with observations older than one hour (or future-dated),
oldest first. It reuses normal price/history processing without individual
alerts. Each listed product shows its last successful observation time and
whether it was verified within one hour of the digest cycle timestamp.
Failed or budget-excluded offers remain visible with an explicit stale-data
warning; successfully rechecked sold-out or no-longer-discounted offers are
excluded. Extra checks can delay delivery. No new options or database migration
are required; the existing reservation-before-delivery crash boundary remains.

Version 1.2.6 excludes exact product URLs confirmed missing (HTTP 404/410)
during preparation from that day's digest and comparison baseline. Transient
failures still retain stale-data warnings. Historical observations are neither
deleted nor relabeled as fresh; later preparations retry missing pages so
returning products can appear again. Ordinary provider diagnostics continue to
report missing pages. This does not change an already sent digest or claim to
restore products removed from Lidl's shop.

Catalog installations publish `sensor.price_watch_storage` with the exact
retained observation count, observed-product count, first and last inserted
observation times and allocated SQLite bytes. These diagnostics are read-only;
Price Watch does not automatically delete, compact or rewrite history.
After explicitly applied retention they also report reclaimable bytes which
SQLite can reuse without an automatic vacuum.

Catalog installations may opt into a read-only Home Assistant retention
preview by adding a positive `retention_preview_days` option. The resulting
`sensor.price_watch_maintenance` reports the selected cutoff and exact total,
removable, retained and protected observation counts. Version 0.26.0 permits
the reviewed count to be sent back through an explicit Home Assistant
`hassio.addon_stdin` action. The App replans under the same lock as monitoring,
rejects a changed count and creates a complete persistent backup before any
positive deletion. Retention is never scheduled and SQLite is never vacuumed.

## Home Assistant repository installation

New installations should add
`https://github.com/rkobrle-alt/price-watch` as a Home Assistant App
repository and install Price Watch from the App store. The repository manifest
uses the published amd64/aarch64 GHCR image, so later releases appear as normal
managed App updates.

An existing `local_price_watch` installation is a different Home Assistant App
identity and must not be uninstalled before migration. Version 0.27.1 provides
an explicit checksummed export to `/share/price-watch-migration` and a
pre-cycle import for the repository App. This preserves the catalog database,
price and availability history and notification reservations. Follow the
backup, migration, verification and rollback procedure in the packaged
`DOCS.md`; adding the repository alone does not transfer `/data`.

Version 0.28.0 treats a Supervisor-requested stop as a successful lifecycle
event. The packaged operator guide includes a stop/restart acceptance check
which verifies that catalog history and notification reservations remain
durable.

## Stable compatibility

Version 1.0.0 declares the verified monitoring behavior stable without
changing the 0.31.0 catalog, discount, email, persistence or Home Assistant
behavior. During the 1.x series, existing public Python exports, CLI commands,
valid App options, published entity contracts and supported persistence
formats remain compatible. Intentional incompatible changes require an
approved architecture decision, an applicable data migration and a new major
version. See `docs/architecture/versioning-and-compatibility.md` for the exact
contract.

## Development

The project requires Python 3.13 or newer.

Run the complete test suite:

```text
python -m pytest
```

Architecture decisions, implementation stories and the roadmap are located in
`docs/`.

## Monitoring efficiency in 1.3.0

Daily email preparation precedes optional retention diagnostics. The preview
runs at process startup and then at most every 24 hours; its timestamp reports
its actual age. Explicit maintenance actions still replan and require a backup
before deletion. No automatic history deletion is introduced.

Missing product pages persist across restarts. Retry after 6 hours, then 1 day,
then 7 days after repeated 404/410 responses. Normal successful refresh restores
the URL to current offers. Known missing URLs are excluded even outside the
200-product digest preparation budget. Transient failures retain warnings.
Partial provider failures stay degraded; full upstream outages can escalate to
failed after three severe cycles. Missing pages are counted separately in the
catalog sensor as missing_product_count, while raw provider errors stay visible.

The update migrates SQLite schema 7 to 8. Preserve a pre-update App backup for
rollback; 1.2.x binaries cannot read the new schema. Existing options, history
and daily reservations are retained. See ADR-0037 and STORY-041.

## Reliable daily delivery in 1.4.0

The managed HA catalog composition persists preparation, external handoff,
HA-service acceptance and uncertainty separately. An interrupted preparation
can resume after App restart. Known pre-execution rejection retries on a later
normal cycle. A timeout, interrupted response or crash during handoff remains
uncertain and is never automatically resent. Acceptance means the HA service
responded successfully; it does not prove receipt in the destination mailbox.

After 30 minutes from the configured local delivery time, the next eligible
cycle can send the digest despite an operational banner failure. A Czech notice
replaces the unverified marketing information. A normally absent banner needs
no notice. No old promotion is reused and no second email follows banner recovery.

sensor.price_watch_digest_delivery exposes ready, preparing, sending, accepted,
uncertain or legacy_reserved, the date, evidence timestamp and promotion flags.
legacy_reserved preserves older date reservations without asserting delivery.
Uncertain candidate baselines are excluded from new/returning-offer comparisons.
New delivery_retry and delivery_uncertain outcomes have explicit health causes.

The App remains one serialized writer. SQLite schema 8 migrates transactionally
to 9; preserve a pre-update App backup for rollback. History, known missing URLs
and older reservations remain intact. Legacy Python callers without a delivery
store retain their existing behavior. See ADR-0038 and STORY-042.

## Observed price history in 1.5.0

Managed daily emails include each qualifying product's observed 30/90-day
minimum, usual price, retained history span, observed-day coverage and latest
price drop detected between daily closing prices. Windows use Prague calendar
dates including today; future, unavailable and other-currency prices are excluded.
The usual price is the exact median of previous daily closing prices within the
90-day window, excluding today. Missing days are not filled. Repeated requests
on one day do not outweigh other days; intraday lows still count toward minima.

Value ratings require a current available observation no older than one hour
and at least seven previous observed days. Excellent means at least 10% below
usual and at the observed 90-day minimum; good means at least 10% below usual.
Smaller reductions, normal and above-usual prices are labelled separately.
Insufficient or stale evidence is explicitly identified. A recorded minimum
is not proof about unobserved prices or other shops. Retention gaps remain visible.

Within the existing new/other sections, supported value ratings rank first.
Qualification, reference discounts, novelty membership and one-email delivery
remain unchanged. Legacy Python calls without history input retain their output.
Only final digest products are analyzed using streamed, indexed SQLite reads;
no new network request, schema migration, option or automatic resend is introduced.
See ADR-0039 and STORY-043.
