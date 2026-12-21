# Data Model: Blocking Rule in RADAR's Configuration Items

Namespace `ioc.ce.radar.config`; item envelope unchanged (see the cognition store spec excerpt
`frontend/spec/cognition-store.openapi.yaml`). Contract of `value`: `frontend/spec/radar-config.schema.yaml`.

## Enforcement (new key `enforcement` in `value`)

| Field | Type | Rule |
|-------|------|------|
| `block_verdicts` | array of strings | distinct values from `suspicious`, `malicious`; `[]` blocks nothing |

No other field. Anything else (not an object, unknown field, other strings, duplicates) is unusable.

## `default` item

The nine tunables (unchanged) plus `enforcement`.

| State of `enforcement` | RADAR at start |
|------------------------|----------------|
| item absent | writes the item: nine tunables + `{"block_verdicts": ["malicious"]}` |
| key absent, nothing unusable | completes the item: adds `{"block_verdicts": ["malicious"]}` and any missing tunable, keeps every other key |
| valid | leaves it as stored |
| unusable | does not rewrite the item; logs the field name |

## Application item (key = MAS id, `metadata.mas_id`)

The seven tunables (unchanged) plus `enforcement`, set once at creation by RADAR: a copy of `default`'s usable rule,
else `{"block_verdicts": ["malicious"]}`. Never rewritten by RADAR. The UI writes an explicit rule for an app and never
removes the key.

## Data migration

None. Items written before this feature are not backfilled: a `default` without the key is completed at the next start
(table above); an application item without the key stays as it is and is read by the UI as "follows the general
rule" until a rule is saved for it. Rollback: older RADAR versions ignore the key and keep it when they complete
`default`.
