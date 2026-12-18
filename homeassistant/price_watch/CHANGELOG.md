# 3.5.0

- Automatické čtení účtenek z vyhrazené složky IMAP po připojení schránky.
- Místní import EML, rozpoznání textu, HTML a PDF, kontrola duplicit a potvrzení nákupu.

# 3.4.0

- Účtenky z PDF, hmotnost, slevy, kupóny a opravy podle obchodu.
- Domácí inventář, upozornění na záruky, kontrola řad X12V a X20V.
- Měsíční HTML report a šest nových senzorů Home Assistantu.

# 3.3.0

- Lokální rozpoznání českých účtenek z fotografie a import textu.
- Přiřazení výrobků, kontrola celkové částky a ochrana před dvojím zápisem.
- Po potvrzení se aktualizují nákupy, čerpání rozpočtu a nákupní seznam.

# 3.2.2

- Require the Parkside brand at the start of sitemap product slugs.
- Skip misleading legacy entries and remove them from pending retries.
- Distinguish a confirmed foreign brand from broken price data.

# 3.2.1

- Allow direct HTTPS app links in daily, weekly and smart alert emails.

# 3.2.0

- Compare four stores with independent availability and refresh status.
- Filter by retailer and compare delivered costs using optional tariffs.

# 3.1.0

- Estimate 7, 14 and 30 day prices and compare delivered baskets.
- Track equipment and estimate missing batteries and chargers.
- Extend historical alerts and show monthly and annual savings.

# 3.0.1

- Skip PLAYTIVE toys mentioning Parkside during discovery and refresh of existing catalog entries.

# 3.0.0

- Add a personal shopping assistant with explained decisions, store savings and projected balance.
- Share price freshness and quantity checks with the shopping list.

# 2.9.0

- Recommend relevant products using the last 180 days of recorded purchases.
- Show reasons, respect monthly budgets and recalculate after undo.
- Include matched suggestions in weekly HTML mail.

# 2.8.0

- Compare Lidl.cz and Hometrio by product type, model and revision.
- Show gross CZK prices, stock, refresh times and packaging warnings.
- Isolate external offers from catalog price history and notifications.

# 2.7.0

- Compare related products locally and find lower-priced alternatives.
- Explain differences in power, packaging and specifications.
- Show available alternatives for out-of-stock products.

# 2.6.0

- Track new pages and future Parkside store dates separately from live prices.
- Include weekly product images and sections for new and upcoming offers.

# 2.5.0

- Compare verified shop labels against 30, 60 and 90 days of observed prices.
- Watch restocks and all-time lows by SKU with email and Companion push.
- Send a separate Sunday shopping digest for HTML digest subscribers.
- Check, back up, archive and optimize SQLite without pruning live history.

# 2.4.1

- Show the latest variant per Lidl page across the dashboard, digest and diagnostics.
- Respect missing pages after URL changes without deleting SKU history.

# 2.4.0

- Add a diagnostic dashboard, recent cycle history and a Home Assistant sensor.
- Retry failed product checks within the normal batch and recheck catalog anomalies.
- Report unexpected discovery losses and suspected product layout changes.
- Back up and verify legacy SQLite databases before schema upgrades.

# 2.3.0

- Estimate the weekly minimum with evidence thresholds and confidence labels.
- Show observed discount cycles, monthly medians and recurring calendar patterns.
- Include supported forecasts in HTML email without changing alert decisions.

# 2.2.0

- Add optional Companion push for reached targets and exceptional discounts.
- Open the shop or update shared favorites and hidden items directly from alerts.
- Keep email reservations independent and expire mobile choices after 24 hours.

# 2.1.0

- Add a shared shopping list with quantities, target prices and budget suggestions.
- Track monthly CZK spending and savings against frozen historical medians.
- Support purchase reversal and reject stale edits across devices.

# 2.0.0

- Rank verified discounts by savings, historical lows and frequency.
- Show 0–100 scores and explanations on the redesigned dashboard and in HTML mail.
- Preserve personal preferences, existing notification rules and stored history.

# 1.9.0

- Add optional target and exceptional discount alerts in text and HTML.
- Prioritize target checks and suppress duplicate alerts across restarts.
- Keep daily delivery independent and preserve existing settings by default.

# 1.8.0

- Add optional SMTP HTML daily email with photos, readable color ratings,
  reference discounts, price history and dashboard links.
- Prioritize target hits, watches and new offers within a bounded 15-card
  preview. Include the complete plain-text digest in the same SMTP action.
- Retain existing text delivery by default, operational notifications, daily
  reservations and SQLite schema 9.

# 1.7.0

- Add a Czech responsive Ingress dashboard for catalog mode with product photos,
  search, filters, top ten discounts, observed 24-hour drops and daily charts.
- Edit favorites, hidden offers and targets live. Restore inherited options from
  each product detail. Shared edits persist in App data independently of schema 9.
- Preserve scheduled delivery and existing history. No host port is exposed.

# 1.6.0

- Configure favorites, exact target prices, hidden offers and category filters
  through native App options, with Czech and English labels.
- Include available explicit watches even without a reference discount. Hidden
  offers override favorites; categories filter remaining qualifying discounts.
- Show fresh same-currency target hits first, other watches next, then ordinary
  discounts with existing history/value evidence. Mark stale targets unverified.
- Seed unknown watched links once, preserve canonical catalog URLs and prioritize
  stale watches within the existing 200-product preparation budget.
- Preserve one-email delivery, discount novelty, history and schema 9. Empty
  preference lists keep existing behavior. Save options and restart to apply.

# 1.5.0

- Add observed 30/90-day minima, daily-median usual price, history span and
  observed-day coverage to each qualifying daily email offer.
- Label excellent/good/lower/normal/above-usual value, short history and stale
  evidence. Show the latest decrease detected between daily closing prices.
- Rank evidence-backed value within existing new/other sections; preserve
  qualifying products, reference-discount rules and delivery reservations.
- Stream existing indexed SQLite history without new network calls or schema
  migration. Schema remains 9. No option changes are required.

# 1.4.0

- Persist daily preparation, handoff, HA acknowledgement and uncertainty.
- Resume interrupted preparation after restart; retry only definite pre-execution
  rejection. Ambiguous handoff cannot automatically resend a duplicate email.
- Send with an explicit Czech notice after 30 minutes of banner failure, on the
  next eligible cycle. Preserve normal absent-banner and one-email behavior.
- Expose sensor.price_watch_digest_delivery and explicit delivery health causes.
- Exclude unconfirmed candidate baselines from new/returning-offer comparisons.
- Migrate SQLite 8 to 9, preserving history and legacy reservations. Keep a
  pre-update App backup; older binaries cannot read schema 9.

# 1.3.0

- Prepare the daily email before retention diagnostics; refresh the optional
  retention preview at startup and then every 24 hours, or after manual action.
- Persist missing-page evidence with 6-hour, 1-day and capped 7-day retries.
  Exclude known missing URLs from digests until a successful fetch restores them.
- Keep partial product failures degraded; missing pages no longer fail health.
  Publish missing_product_count separately. Raw provider errors remain visible.
- Migrate SQLite schema 7 to 8 without losing history or email reservations.
  Preserve a pre-update App backup; older binaries cannot read schema 8.

# 1.2.6

- Exclude product URLs confirmed missing (HTTP 404/410) during daily preparation from that digest. Keep transient-failure warnings, historical observations, retries and daily duplicate protection.

# 1.2.5

- Accept the official Lidl Plus coupon host in daily promotion banners, fixing blocked daily digests. Keep strict link validation and duplicate prevention.

# Changelog

## 1.2.4

- Stream retention-preview observations instead of loading the complete raw
  and decoded history into memory. Preview memory now scales with distinct
  products and currencies, not the number of historical observations.
- Preserve exact retention counts, historical-price protection, validation,
  manual backup-before-delete behavior and all notification contracts.
- Explicit retention apply retains only candidate sequence identifiers in
  addition to the compact guards; it still creates a complete database backup.

## 1.2.3

- Deduplicate exact product URLs before daily-digest refresh batching, fixing
  `product_urls must be unique` crashes when distinct stored IDs share a URL.
- Preserve first-request order, 25-URL batch limits and provider validation.
- Retain all product histories and existing freshness labels; do not merge
  identities or copy a successful observation to an older alias.
- Preserve one daily email and existing reservation compensation.

## 1.2.2

- Convert malformed product HTTP status lines (BadStatusLine, including
  RemoteDisconnected) into per-product transport errors instead of terminating
  the monitoring process.
- Report `[HTTP protocol error]` without exposing the raw response line.
- Continue processing later products without additional malformed-response
  retries. Preserve the existing IncompleteRead retry, data and email policies.

## 1.2.1

- Include HTTP status and safe timeout, DNS, TLS, connection, decoding or I/O
  categories in text-client product retrieval errors.
- Identify exhausted incomplete-response retries without logging response
  bodies, headers or arbitrary network exception text.
- Preserve exception boundaries, retry counts, catalog discovery, stored data
  and all daily/weekly notification behavior.

## 1.2.0

- Recheck up to 200 stale qualifying offers before the daily email, using
  existing reference-price and history processing without individual alerts.
- Show per-product successful observation times and one-hour freshness labels,
  with aggregate counts and honest warnings for unverified offers.
- Recompute the digest after rechecks so newly sold-out or insufficiently
  discounted products are excluded before the novelty baseline is saved.
- Include preflight provider failures in existing operational/weekly reporting.
- Preserve App settings, SQLite schema 7 and one-email-per-day reservations.
- Additional checks may delay delivery; the existing hard-crash window between
  reservation and delivery is unchanged in semantics and longer in duration.

## 1.1.1

- Retry one prematurely terminated HTTP response before reporting a transport
  failure.
- Convert a repeated incomplete Lidl response to the established per-product
  or catalog error boundary instead of terminating the App process.
- Preserve all monitoring, notification, persistence and option semantics.

## 1.1.0

- Add one durable Czech summary of preceding-week operational errors.
- Make immediate incident/recovery email and weekly reporting independently
  configurable while preserving omitted-option behavior.
- Default new App installations to Monday 08:00 Europe/Prague weekly reporting
  and suppress immediate service email.
- Migrate SQLite schema 6 to 7 without changing catalog or observation data.
- Preserve real-time health sensors and the daily discount digest.

## 1.0.0

- Declare the proven Price Watch behavior and public integration contracts
  stable under Semantic Versioning.
- Preserve all 0.31.0 monitoring, daily-email, persistence, option and entity
  behavior without a data migration.
- Enforce dependency direction across the complete Python source tree.
- Verify matching runtime, Python package and Home Assistant App versions.

## 0.31.0

- Separate newly qualifying and returning discounts from already listed
  discounts within the same daily email.
- Establish the first post-upgrade digest as a quiet comparison baseline.
- Persist canonical daily digest memberships across App restarts.
- Migrate SQLite schema 5 to 6 without changing existing catalog, observation,
  reservation or operational-health rows.

## 0.30.0

- Add durable `ok`, `degraded` and `failed` operational health across restarts.
- Distinguish catalog, transport, provider-data, total, partial and promotion
  failures.
- Send one retryable sustained-failure email and one acknowledged-incident
  recovery email.
- Publish `sensor.price_watch_health` and
  `sensor.price_watch_daily_digest` without changing existing sensors.
- Migrate SQLite schema 4 to 5 while preserving catalog, observations and
  notification reservations.

## 0.29.0

- Read the current Lidl Czech Republic daily marketing offer from the public
  storefront home page.
- Include the offer text and its validated Lidl link in the single daily
  discount digest.
- Retry the digest after a temporary or malformed promotion response instead
  of sending an incomplete summary.

## 0.28.0

- Treat a Home Assistant Supervisor stop as a graceful process shutdown.
- Preserve completed-cycle diagnostics and exit successfully on `SIGTERM`.
- Keep Ctrl+C and all established configuration and operational error codes.
- Document stop, restart and durable-state production acceptance checks.

## 0.27.1

- Selects the migration export state from the configured monitoring mode.
- Safely ignores an inactive legacy state artifact left by an earlier mode
  transition without reading, exporting, modifying or deleting it.

## 0.27.0

- Add managed Home Assistant repository installation and update guidance.
- Add a serialized, read-only migration export to the shared directory.
- Add explicit checksum-protected state import before the first managed-App
  monitoring cycle.
- Preserve catalog history, alert reservations and daily-digest reservations
  across the local-to-repository identity hand-off.
- Retain the stopped local App as the immediate migration rollback path.

## 0.26.0

- Add an explicit Supervisor-stdin action for a reviewed retention preview.
- Replan and reject stale removable counts before every possible mutation.
- Serialize maintenance with monitoring and back up persistent data first.
- Republish the maintenance sensor after every accepted command.
- Keep retention unscheduled and preserve schema version 4 without vacuum.

## 0.25.0

- Add an opt-in read-only retention preview for catalog installations.
- Publish exact plan counts through `sensor.price_watch_maintenance`.
- Keep retention apply, backup creation, deletion and vacuum outside the App.
- Preserve existing installations when the optional window is omitted.

## 0.24.0

- Add previewable, manually invoked SQLite observation retention.
- Require a complete new backup before every explicit apply operation.
- Preserve recent rows, latest product state and historical-high price rows.
- Report reclaimable SQLite bytes without automatic vacuum or App deletion.

## 0.23.0

- Add read-only SQLite observation counts and allocated-size diagnostics.
- Publish storage health through `sensor.price_watch_storage`.
- Attempt a warning state before propagating catalog persistence failures.
- Preserve schema version 4 and all retained history without compaction.

## 0.22.0

- Add a backward-compatible catalog option for individual notifications.
- Disable individual product email in new packaged installations.
- Keep one daily digest with all current qualifying discounts and URLs.
- Preserve catalog monitoring, history, status and existing option behavior.

## 0.21.0

- Publish a numeric count of currently qualifying discounted Parkside products.
- Publish current catalog/provider error count and latest completed check time.
- Expose delivered and suppressed individual-alert diagnostics.
- Preserve the existing `sensor.price_watch_catalog` health state contract.

## 0.20.0

- Publish one aggregate `sensor.price_watch_catalog` health representation.
- Report retained, observed, available and qualifying-discount product counts.
- Expose durable last discovery and refresh-attempt timestamps.
- Preserve fixed-amount-only catalog configurations and explicit mode.

## 0.19.1

- Treat Lidl schema.org `OnlineOnly` offers as available products.

## 0.19.0

- Add an optional daily digest of currently available qualifying discounts.
- Use Europe/Prague calendar time with a configurable `HH:MM` delivery time.
- Persist one digest reservation per local date in SQLite schema version 4.
- Include an explicit empty digest when no product currently qualifies.
- Package official IANA timezone data for consistent daylight-saving behavior.

## 0.18.0

- Compare catalog prices with provider original prices or historical highs.
- Default catalog price-drop alerts to 20 percent and available products.
- Persist logical-price notification reservations in SQLite.
- Suppress repeated email for an unchanged qualifying product price.
- Migrate valid SQLite schema versions 1 and 2 to version 3.

## 0.17.0

- Discover Parkside catalog candidates from the published Lidl sitemap.
- Refresh one durable, fairly ordered product batch per cycle.
- Store catalog membership and exact observation history in SQLite.
- Migrate valid catalog schema version 1 databases transactionally to version 2.
- Preserve the existing explicit URL and JSON persistence mode.
## 0.14.0

- Publish cycle health as `sensor.price_watch_status`.
- Publish exact monetary product sensor states after completed cycles.
- Continue monitoring when status publication alone fails.
## 0.13.1

- Use the verified SMTP-backed Home Assistant notify entity by default.
- Preserve configurable notification delivery for other installations.

## 0.13.0

- Add continuous Lidl Parkside monitoring.
- Persist comparison state in Supervisor-managed App storage.
- Deliver notifications through a configurable Home Assistant notify entity.
