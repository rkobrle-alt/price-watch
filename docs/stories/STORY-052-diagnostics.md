# STORY-052 — Diagnostics and recovery

Implementation-ready. Export retry_batch from core.recovery. Prioritize a
bounded number of due URLs, retaining target and normal rotation. Persist
only the retry schedule, discovery evidence and twelve recent summaries in
diagnostics.json. Distinguish parse, transport, missing and delivery outcomes.
Expose sensor.price_watch_diagnostics and a read-only dashboard. Verify
restart, cooldown, recovery, failed storage, old schema backup, browser
layout and deployment. Keep daily and smart delivery ledgers unchanged.
