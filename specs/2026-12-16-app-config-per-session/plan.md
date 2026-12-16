# Implementation Plan: Per-Application Settings for New Sessions

**Branch**: `feat/2026-12-16-app-config-per-session` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/2026-12-16-app-config-per-session/spec.md`

## Summary

Feature 2026-12-15 creates a per-MAS-id item in `ioc.ce.radar.config` but nothing reads it. This
feature reads it. The first time the checker collects a session it learns the session's MAS id
(the existing `MasIdCache`, shared with detection), reads that application's item, and fixes four
per-session limits on the `Session` for its whole life: `max_events_per_session`,
`events_page_size`, `event_index_delay_seconds`, `running_session_max_age_seconds`. Each limit is
the item's value when valid, else the server-wide value. The other three tunables of the item
stay server-wide. A new small module does the choosing; `SessionStore` and the checker read the
limits from the session instead of from process-wide values.

## Technical Context

**Language/Version**: Python 3.13
**Primary Dependencies**: FastAPI, httpx, pydantic / pydantic-settings, prometheus-client, `ioc-scope-client` 0.2.0 (all existing; nothing new)
**Storage**: the existing cognition store item kind `config`, read only; no new item, no schema change, so no `db-migration.md` (N/A). Session limits live in memory on `Session`.
**Testing**: pytest, `httpx.MockTransport` through `tests/fake_scope.py`, existing `tests/unit` and `tests/integration`
**Target Platform**: Linux container; developed on macOS
**Project Type**: web-service (single project, `ioc-radar/`)
**Performance Goals**: `/health`, `/metrics`, `/callback` < 1 s and 100 events/s unchanged; one MAS-id lookup (already done today) and one store read per new session, inside the checker loop, never in the callback
**Constraints**: lookup and read share the existing check timeout; any failure falls back to server-wide values and never fails the collection; failure reasons are status codes or class names; no event content, credentials or URLs logged or stored; the item is never written by this path; metric labels bounded; one instance
**Scale/Scope**: four limits per session; one read per session (no item cache, see research R3)

## Constitution Check

| Principle | Status |
|-----------|--------|
| I Spec as source of truth | Pass: spec exists; CLAUDE.md "Stored configuration" line updated at the end (per-MAS items now consumed). |
| III Test-first | Pass: tasks put failing tests first per story. |
| IV Documentation | Pass: `docs/configuration/index.md` states which tunables an application can override; `make ci-docs` stays green. |
| V Security | Pass: only whitelisted numeric tunables read; ids logged with `%r`; no content. |
| VI Simplicity | Pass: no live reload, no item cache, no new setting; one new module. |

Post-design re-check: unchanged, no violations; Complexity Tracking not needed.

## Project Structure

### Documentation (this feature)

```text
specs/2026-12-16-app-config-per-session/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/observability.md
└── tasks.md            # /speckit.tasks
```

### Source Code (repository root)

```text
ioc-radar/
├── src/ioc_radar/
│   ├── session_settings.py   # NEW: SessionSettingsResolver (imports SessionLimits from sessions.py)
│   ├── sessions.py           # SessionLimits; Session carries its limits; SessionStore.set_limits(); store
│   │                         #   defaults used until set; per-session age and index delay
│   ├── checker.py            # after the first page of a session without limits: resolve once;
│   │                         #   page size read from the session
│   ├── mas_id.py             # MasIdCache.known(session_id) (lookup failed vs. no id)
│   ├── metrics.py            # counter session_settings_total{source,reason}
│   └── main.py               # one MasIdCache shared by checker resolver and DetectionService
├── tests/unit/               # test_session_settings.py, test_sessions.py (limits),
│                             #   test_checker.py (page size), test_metrics_session_settings.py
└── tests/integration/        # test_app_settings_per_session.py
docs/configuration/index.md   # which tunables an application item can change
CLAUDE.md                     # Stored configuration line
```

**Structure Decision**: single project; one new module beside `store_config.py`, reusing its
`read_config_item` and `parse_stored` and the `APPLICATION_FIELDS` names.

## Design

1. **When**: `ScopeChecker._collect`, after a page is stored for a session whose `limits` is
   `None`. The session's events are needed first because the MAS-id lookup removes the
   `<service_name>_` prefix using them. The first page therefore uses the server-wide page size;
   the spec's assumption allows this.
2. **Resolve** (`SessionSettingsResolver(settings, ce_id, mas_ids, metrics).resolve(client, session_id, events) -> SessionLimits | None`, the CE id from the same provider as detection, the read inside the check deadline):
   - `MasIdCache.resolve`; if the lookup failed (`not known`), return `None`: limits stay unset
     and the next round tries again (same cost as detection's own retry).
   - no MAS id or `default`: server-wide limits, reason `no_application`; no CE id yet: `no_ce_id`.
   - `read_config_item(client, settings, ce_id, mas_id)`: failure → server-wide, reason
     `store_unreachable`; not found → `no_item`; not an object → `invalid_item`.
   - `parse_stored(value, SESSION_FIELDS)`: valid fields override; invalid ones fall back per
     field (reason `invalid_value`, logged with the field name only); all valid → source
     `application`.
   - never raises: any exception is caught and treated as `store_unreachable`.
3. **Apply**: `SessionStore.set_limits(session_id, limits)` replaces the event deque with one of
   the new `maxlen` (events kept; if shrinking, oldest are dropped and `events_dropped` is set
   as an overflow does today) and stores the other three values on the session. Once set,
   limits never change (FR-005). If the session already ended with its final request pending, `final_ready_at` is recomputed from the stored end receipt time and the session's own delay.
4. **Use**: `expire_stale` compares each session's idle time with its own max age; `_end` uses the
   session's own index delay; `_collect` passes the session's page size to the request;
   `add_events` uses the session's cap. A session without limits uses the store's constructor
   values, exactly today's behaviour (FR-012).
5. **Observe**: counter `session_settings_total{source="application|mixed|server",reason}`
   (bounded labels, see contracts) and one info log per fallback by application id (`%r`),
   setting names and reason.
6. `max_ended_sessions`, `check_interval_seconds`, `check_timeout_seconds` are not read from the
   item (FR-003).
