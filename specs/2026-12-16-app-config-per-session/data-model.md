# Data Model: Per-Application Settings for New Sessions

No stored data changes. The item `ioc.ce.radar.config` / `<mas_id>` (model `ApplicationConfig`, seven fields) is only read.

## SessionLimits (in memory, defined in `sessions.py`, frozen, one per session, set once)

| Field | From item field | Server-wide source | Used by |
|-------|-----------------|--------------------|---------|
| `max_events` | `max_events_per_session` | `Settings.max_events_per_session` | session event cap |
| `events_page_size` | `events_page_size` | `Settings.events_page_size` | page size of each request |
| `index_delay_seconds` | `event_index_delay_seconds` | `Settings.event_index_delay_seconds` | wait before the final request |
| `max_running_age_seconds` | `running_session_max_age_seconds` | `Settings.running_session_max_age_seconds` | idle expiry |

Plus `source` (`application`, `mixed` or `server`) and `reason`. The session also keeps the receipt time of its end, so a late `set_limits` can recompute the final-request time.

A field the item lacks takes the server-wide value without complaint (the service always writes all seven).

Validation: each value is checked on its own with the constraint of its setting (`parse_stored`, strict), so one bad field falls back alone.

## Session (extended)

`limits: SessionLimits | None` — `None` until chosen; then fixed. While `None`, the store's constructor values apply.

## Outcome and reason

| source | reason | When |
|--------|--------|------|
| application | `item` | all four values from the item |
| mixed | `invalid_value` | at least one field unusable, the rest from the item |
| server | `no_application` | no MAS id, or the reserved `default` key |
| server | `no_ce_id` | CE id not issued yet |
| server | `no_item` | the application has no item (yet) |
| server | `invalid_item` | the item is not an object |
| server | `store_unreachable` | read failed or timed out (status code or class name logged) |

State transitions: `limits: None → SessionLimits` once; a failed MAS-id lookup leaves `None`.
