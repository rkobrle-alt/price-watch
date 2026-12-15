# STORY-048 — Buying advice

Implementation-ready. Export immutable Advice and recommend from core.advice.
Use prior local daily closes within 90 days. Start at 40, add twice the
percentage saved (up to 40), plus up to ten points each for rarity and
matching the low on savings. Clamp to 0–100. Withhold scores without a
positive median, seven prior days or a fresh available price. Dashboard
shows up to ten visible discounted offers scoring at least 50. Explain
scores in the responsive catalog and bounded HTML cards. Verify boundaries,
ties, stale history, SQLite, email parity, mobile and desktop interactions.
