# Contract: Observability of session settings

## Metric

`session_settings_total{source, reason}` — counter, one increment per session when its limits are fixed.

- `source`: `application` | `mixed` | `server`
- `reason`: `item` | `no_application` | `no_ce_id` | `no_item` | `invalid_item` | `invalid_value` | `store_unreachable`
- Labels are fixed sets; an unexpected value creates no series. No session or application id is a label.

## Logs

- Every session that does not get all four values from its item, including one with no application id, logs one INFO line: `Session settings: session=%r application=%r source=<source> reason=<reason> fields=<names>` (`application=None` when there is none). For `store_unreachable` the detail is a status code or class name.
- Item used: DEBUG line with the same fields and `source=application`.
- Never logged: values of the item, event content, intent or response text.

## Store

Read only: `GET store` for namespace `ioc.ce.radar.config`, key = MAS id. This feature never writes it.
