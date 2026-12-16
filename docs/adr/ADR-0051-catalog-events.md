# ADR-0051 — Page discovery and scheduled store offers

Accepted for 2.6. Use catalog first_seen_at per external page, excluding
initial imports. Keep future store dates from Lidl's product grids separate
from observations, stock, price history and alert decisions. Read a bounded
set of dated Czech campaigns every six hours, retaining recent evidence on
failure for at most a day. Use Prague calendar boundaries and validated
links. Render both sections and safe product thumbnails in weekly mail.
