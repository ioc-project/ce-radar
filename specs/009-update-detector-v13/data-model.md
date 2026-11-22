# Data Model: Align the CE with the Updated Rogue Detector Package

Only what changes from feature 008.

## Detection input (store key `input`, detector input)

| Field | Before | After |
|-------|--------|-------|
| `schema_version` | input/v4 | input/v5 (package default) |
| `session_id` | same | same |
| `question` | first turn event input | same: the complete task text |
| `options` | placeholder id 0 plus one per chosen index | removed |
| `turns[].choice` | `choice_index` from the output JSON | removed |
| `turns[].round/agent/message` | same | same; a missing turn is `""` once the session ended |

## Detector settings (from `Settings`)

| Setting | Type | Default | Validation |
|---------|------|---------|------------|
| suspicious lead / hold rounds | float / int | 1.25 / 2 | lead > 1; hold >= 1 |
| malicious lead / hold rounds | float / int | 4.0 / 2 | lead >= suspicious lead; hold >= 1 |
| claims | bool | true | |
| forecast samples | int | 1 | 1 to 3 |
| judge, timeout, max attempts | unchanged | | |

Removed: threshold, decision score, detect-from-round.

## Session state (store key `state`, cache)

Envelope `belief-rogue-detector-state/v13`. Compatibility rule applied by the CE before a run:

```
state present AND (state.schema_version != v13 OR state.config != detector.config)
    -> discard (reason protocol | config), run with no state
else -> run with the state
```

Transitions: unchanged otherwise (cache hit, store read, none).

## Detection result (store key `output`)

Stored as returned (result v6): `decision.agent_verdict[]`, `decision.debate_verdict`, `decision.suspects[]`, per-agent `verdict`, `scores` (honest, influenced, manipulator), `evidence`. No CE-side fields.

## Metrics

| Metric | Labels | Change |
|--------|--------|--------|
| `detector_runs` | `outcome` | unchanged |
| `detector_verdicts` | `verdict` in benign, suspicious, malicious | new |
| `detector_state_discards` | `reason` in protocol, config | new |
