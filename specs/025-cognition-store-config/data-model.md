# Data Model: Cognition Store Configuration

Namespace: `ioc.ce.radar.config` (`ITEM_KINDS` gains `config`). Item identity: `ce_id` + namespace + key. Item metadata carries no `session_id`; per-application items carry `mas_id`.

## ServerConfig (key `default`)

| Field | Type | Constraint (same as `Settings`) |
|-------|------|----------------------------------|
| check_interval_seconds | float | > 0 |
| check_timeout_seconds | float | > 0 |
| max_events_per_session | int | > 0 |
| max_ended_sessions | int | > 0 |
| events_page_size | int | 2 ≤ n ≤ 1000 |
| event_index_delay_seconds | float | ≥ 0 |
| running_session_max_age_seconds | float | > 0 |
| mas_id_cache_size | int | ≥ 1 |
| state_cache_max_mib | float | > 0 |

Extra fields are ignored on read and never written. Absent fields are filled from startup `Settings`.

## ApplicationConfig (key = MAS id)

The first seven fields of `ServerConfig` (check interval … running-session max age). Created once from the effective `default`; never rewritten by the service.

## Rules and transitions

- `default`: absent → written (all nine); present → read, invalid fields fall back and are logged, absent fields filled and the item rewritten; present and complete → untouched.
- application entry: absent → written; present → untouched.
- Key `default` is reserved: a MAS id `default` is skipped.
