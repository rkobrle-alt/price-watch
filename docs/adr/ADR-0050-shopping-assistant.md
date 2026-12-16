# ADR-0050 — Verifiable savings and shopping events

Accepted for 2.5. Separate an explicitly struck shop price from the inferred
reference. Match the main price to the same observation. Use prior local
daily closes and available, same-currency SKU history. Never infer intent.
Send watched stock transitions and new lows via existing channel claims.
Keep Sunday's shopping report independent of daily delivery and operational
summaries. Claim before dispatch and preserve uncertain claims.
Use a checked rolling SQLite backup before weekly optimization and a
compressed historical export. Do not remove live prices, edit user
backups, or change schema 9.
