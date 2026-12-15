# ADR-0044 — Evidence-based buying advice

Accepted for 2.0. Reference markdowns can coexist with ordinary selling
prices. Supersede ADR-0041 ranking with observed value. Core derives a
nullable score, reason and action from the same assessment in both views.
Add an optional count of prior closes at or below today's price. This
preserves old constructors and avoids a migration or external service.
Independent browser heuristics could disagree with email. Retain the
ADR-0042 priority groups and size limits, sorting within groups by score.
Keep existing alerts, preferences, retention and daily reservations intact.
