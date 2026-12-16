# ADR-0053 — Cross-shop comparisons

Accepted for 2.8. Compare Lidl CZ against the public Czech Parkside category
at Hometrio. Limit the adapter to two fixed pages per scan. Keep the
external cache separate from the catalog, price history and delivery state.
Require the same type, full model and revision. Reject conflicting bundles,
show uncertain contents without computing savings, and compare only
available CZK prices no older than 24 hours. Never follow scraped URLs.
