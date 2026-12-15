# ADR-0041 — Ingress catalog dashboard

Accepted for 1.7. Supervisor authenticates the shared installation. Only its
ingress proxy may reach the internal HTTP server. No host port, HA API relay,
new credentials or remote scripts. Require a custom header and bounded JSON
for edits, never accept paths or remote URLs as input. Use relative routes.

The HA composition root connects a private Infrastructure HTTP adapter to
the page-aware catalog, retained history and live preferences. Dashboard edits
override individual v1.6 options by stable SKU UUID in a separate atomic file
in /data. Reset restores inherited configuration. Existing schema 9 and the
CLI remain unchanged. The daily workflow reads the merged choices on demand.
A separate Lovelace card would require additional installation and access to
history outside the App. Rewriting Supervisor options would require additional
permissions and restarts. The dashboard shares choices across authorized users.

Rank available deals by reference discount with observation age shown. Compare
the earliest and latest available observations within 24 hours in one currency.
Use the existing target policy and history engine. Filters are local to the view.
