# ADR-0046 — Companion push and notification actions

Accepted for 2.2. Extend ADR-0043 with optional mobile_notify_services
restricted to explicitly selected notify.mobile_app_* services. Keep email
and push episode files separate to isolate delivery errors. Share assessment
and decision logic. One push per product and destination, best effort.

Use the existing Core REST proxy and filtered server-sent events for
mobile_app_notification_action. A separate automation would require setup
outside the app. No public webhook or additional permissions. Generate
unguessable one-time identifiers bound to a single product and preference,
stored privately for at most 24 hours of validity. Consume before editing.
An event can never supply a product ID or a service name. The purchase
action opens a validated Lidl HTTPS product URL and never places orders.
Preference edits share the Ingress lock and persistence. No push by default.
