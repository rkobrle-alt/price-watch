# Price Watch

Open Asistent to see what to buy, defer or check against your monthly budget.

Open Pro vás to see recommendations based on your recorded purchases.

Open Porovnání obchodů to compare matching Czech listings, stock and prices.

Open Levnější alternativy or use the comparison button on a product card
to compare up to five in-stock options.

Open Novinky for first discoveries and Chystá se for announced store dates.
Weekly HTML reports now include product photos.

Use Naskladnění and Minimum on each card. Open the chart for historical
comparisons and Diagnostika for database care. See DOCS.md for weekly mail.

Open Diagnostika to inspect recent checks, stale prices, image failures,
digest status and automatic recovery. See DOCS.md for thresholds.

Open Graf, odhad a cíl for a seven-day outlook, promotion timing and
monthly price history. See DOCS.md for data requirements and limitations.

In version 2.2, enable smart alerts and add selected notify.mobile_app_*
services to mobile_notify_services for actionable mobile notifications.

Open Moje nákupy in version 2.1 to plan quantities, set a monthly CZK limit
and record paid amounts against historical prices. See DOCS.md.

Version 2.0 adds a responsive dashboard with explained scores, a daily
top ten and matching recommendations in HTML mail. See DOCS.md.

Enable smart_alerts_enabled in catalog mode for immediate alerts when a
refresh detects a target hit or a history-backed exceptional discount.
The default discount threshold is 40%. See DOCS.md for delivery rules.

Version 1.8 supports a photo-rich HTML daily digest for SMTP notify entities.
Enable daily_digest_html and restart to apply. See DOCS.md for requirements.

Open the v1.7 web UI in catalog mode for photos, price charts, search and
live favorites, targets and hiding. Dashboard edits apply to the next daily
email without restarting. See DOCS.md for shared preference behavior.

Price Watch automatically discovers Lidl Czech Republic Parkside catalog
candidates, refreshes products in durable bounded batches and delegates
notifications to a Home Assistant notify entity.
Available products at least 20 percent below their approved reference price
are included in the daily summary.

Version 1.6 adds optional favorites, target prices, hidden offers and category
filters in the App Configuration tab. Explicit available watches appear even
without a reference discount; fresh same-currency target hits are listed first.
Empty preferences preserve the existing summary. Save and restart to apply;
see the personal-watch examples in `DOCS.md`.

New installations send one daily discount digest at 08:00 Europe/Prague and
disable separate per-product email. Existing installations retain their
current behavior until `daily_digest_enabled` and
`individual_notifications_enabled` are configured.
The digest includes the current yellow Lidl Czech Republic daily offer and a
validated Lidl link when the storefront publishes one.

Existing explicit product URL monitoring remains supported. See `DOCS.md` for
catalog, compatibility, persistence and operation details.

Catalog installations also publish non-destructive SQLite observation counts,
boundary timestamps and allocated size through
`sensor.price_watch_storage`.
Version 0.24.0 additionally reports reusable SQLite bytes after an explicitly
invoked external maintenance operation. Normal App cycles never delete or
compact history.

Version 0.25.0 can optionally publish a read-only retention plan through
`sensor.price_watch_maintenance`. Version 0.26.0 adds an explicit, confirmed
Home Assistant action for applying exactly the reviewed removable count after
a fresh validation and persistent backup. See `DOCS.md` before enabling the
action. Retention is never automatic and no vacuum is performed.

Version 0.27.0 supports installation and later updates through the Price Watch
GitHub App repository. Existing `local_price_watch` users must use the
documented checksummed export/import hand-off because Home Assistant assigns
the repository installation a separate persistent App identity. The local App
is retained, stopped, until the migrated installation has been verified.

Version 0.28.0 handles a Home Assistant Supervisor stop as a successful,
prompt shutdown. Restart continues from the same persistent catalog and
notification-reservation state.

Version 0.29.0 adds the current Lidl Czech Republic daily offer to the daily
discount digest. A temporary offer retrieval failure is retried on a later
cycle without interrupting product monitoring.

Version 0.30.0 adds durable operational health and daily-digest diagnostics.
One or two consecutive failed cycles are degraded; the third is failed and
sends one operational alert. A later healthy cycle sends one recovery message.

Version 0.31.0 separates newly qualifying and returning discounts from
previously listed discounts inside the same daily email. The first digest
after upgrade establishes the comparison baseline without marking existing
items as new.

Version 1.0.0 declares these verified behaviors stable. The release changes no
monitoring, notification, persistence, option or entity semantics from
0.31.0. Existing managed installations update in place and keep SQLite schema
6 and their current App configuration.

Version 1.1.0 keeps live health sensors while new installations suppress
immediate incident and recovery email. When the preceding week contained an
error, one Czech operational summary is delivered from Monday 08:00
Europe/Prague. Durable weekly reservations use SQLite schema 7.

Version 1.1.1 retries one prematurely terminated Lidl HTTP response and maps a
repeated failure to the existing provider or catalog error boundary instead of
terminating the App.
