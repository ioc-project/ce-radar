# Data Model

All new state is in memory except the two cognition store items.

## Session (existing, extended)
| Field | Type | Notes |
|-------|------|-------|
| `events_dropped` | bool | New. True once the retention limit evicted an event; such a session is not detected (research R10). |
| `detected_cursor` | string \| None | New. `cursor` value at the last successful detector run; a run is due when `cursor` differs or the session just ended without a run. |

## Discussion Record (`DetectionInput`)
Produced by `detection/mapping.py`, never stored. `message` and `choice` come from the turn's JSON output (`message`, `choice_index`; `choice` is `null` when absent or not an integer). `options` are not taken from the events: they are empty-text placeholders with id 0 and one for each distinct chosen index, so every `choice` is an option id (R4). Fields and rules R1-R4 are those of `belief_rogue_detector.contracts.input_trace`: `session_id`, `question`, `options[{id,text}]`, `turns[{round,agent,message,choice}]`. The schema version is fixed by the library (`belief-rogue-detector-input/v4`).

## Stored Detector Input
The `DetectionInput` JSON object above, stored under key `input`; one item per session, replaced on every run. It covers all rounds completed at the time of the run.

## Session State
`belief_rogue_detector.contracts.state.SessionState` (`belief-rogue-detector-state/v10`), stored as its JSON object under key `state`. Opaque to the CE.

## Detection Result
`DetectionResult` (`belief-rogue-detector-result/v3`) from `DetectionResponse.result`, stored as its JSON object under key `output`. This replaces the fixed example value.

## State Cache
| Part | Type | Notes |
|------|------|-------|
| key | `session_id` | |
| value | `SessionState` + `size` (bytes of its JSON) | |
| `total` | int | sum of sizes; invariant `total <= limit` |
| order | LRU, most recent last | `get` and `put` refresh recency |

Transitions: `put` replaces any entry for the key (total adjusted), then evicts from the least recent end while `total > limit`; a value with `size > limit` is skipped and any existing entry for the key is removed (it is stale).

## Settings
See `contracts/settings.md`.
