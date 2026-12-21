# Implementation Plan: Blocking Rule in RADAR's Configuration Items

**Branch**: `feat/2026-12-21-config-enforcement` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/2026-12-21-config-enforcement/spec.md`

## Summary

RADAR's config items in `ioc.ce.radar.config` gain the key the detection UI already writes:
`enforcement = {"block_verdicts": [...]}`. `store_config.plan_default` treats `enforcement` as one more
field of `default`: absent → written as `{"block_verdicts": ["malicious"]}` (with a new item, or when
completing an existing one); present and valid → untouched; present and unusable → logged by name, the item
is not rewritten. `ApplicationConfigRegistrar` copies the usable `enforcement` of the stored `default` into
a new application item, else `["malicious"]`. RADAR reads `enforcement` only to copy it: nothing acts on
it. The UI stops removing the key: an app rule is always written explicitly. One contract,
`frontend/spec/radar-config.schema.yaml`, is checked by RADAR's tests too.

## Technical Context

**Language/Version**: Python 3.13 (service); TypeScript 5 strict, React 19 (UI)
**Primary Dependencies**: pydantic, `jsonschema`, `pyyaml` (dev) for the contract test; all existing, nothing new
**Storage**: SCOPE cognition store via `ioc_radar.store` (unchanged helpers); no migration (data-model.md)
**Testing**: pytest with `tests/fake_scope.py` (`tests/unit/test_store_config_*`); UI by `npm run build` and by hand
**Target Platform**: Linux container; developed on macOS
**Project Type**: web-service (`ioc-radar/`) plus the static UI (`frontend/`)
**Performance Goals**: no change: the extra work is one dict check at start and one at application creation
**Constraints**: never rewrite a stored rule; log field names only; no credential or event content
**Scale/Scope**: one key in `default`, one key per application item

## Constitution Check

| Principle | Status |
|-----------|--------|
| I Spec as source of truth | Pass: spec approved by the user (choices B, "malicious", write only). |
| III Test-first | Pass: tasks put the failing tests (merge, registrar, contract) before the code. |
| IV Documentation | Pass: `docs/configuration/index.md` new subsection; CLAUDE.md lines; UI README. |
| V Security | Pass: the rule is a closed enum; unusable values are logged by field name only. |
| VI Simplicity | Pass: no new setting, no new module, no consumer of the rule (out of scope). |

Post-design re-check: unchanged; Complexity Tracking not needed.

## Project Structure

### Documentation (this feature)

```text
specs/2026-12-21-config-enforcement/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/store-config-items.md
├── checklists/requirements.md
└── tasks.md            # /speckit.tasks
```

### Source Code (repository root)

```text
ioc-radar/
├── src/ioc_radar/store_config.py      # ENFORCEMENT_FIELD, DEFAULT_ENFORCEMENT, parse_enforcement;
│                                      # plan_default and ApplicationConfigRegistrar._values use them
├── tests/unit/test_store_config_merge.py      # default: absent / completed / kept / unusable
├── tests/unit/test_store_config_registrar.py  # app item: copy / fallback / never rewritten
└── tests/unit/test_store_config_contract.py   # NEW: written items valid against the shared schema
frontend/
├── spec/radar-config.schema.yaml      # descriptions: who writes enforcement, app copy at creation
├── src/blocking/rules.ts              # withAppRule keeps an explicit rule
├── src/blocking/store.ts              # writeRules never removes the key
└── README.md
docs/configuration/index.md            # "Blocking rule (`enforcement`)" subsection
CLAUDE.md                              # constraints and UI lines
```

**Structure Decision**: no new module; `enforcement` is handled next to the tunables in `store_config.py`, outside
`ServerConfig` / `ApplicationConfig` (research R1).

## Design Notes

- **`parse_enforcement(value) -> (state, rule)`**: `state` is `absent` (no key), `valid` or `invalid`. Valid means a
  JSON object with exactly `block_verdicts`, a list of distinct strings from `{"suspicious", "malicious"}`. Checked
  strictly, like the tunables.
- **`plan_default`**: `invalid` gains `"enforcement"` when the stored rule is unusable (so the item is not rewritten,
  as for any unusable tunable); when the rule is absent and nothing is unusable, `write` gets
  `enforcement = DEFAULT_ENFORCEMENT` (alone or with the missing tunables). An absent `default` is written with the
  nine tunables and `DEFAULT_ENFORCEMENT`. `effective` and `applied` concern tunables only.
- **`ApplicationConfigRegistrar._values`**: from the `default` it already reads, the app item gets the parsed rule when
  valid, else `DEFAULT_ENFORCEMENT` (also when the read fails). `ensure` is unchanged (create only when absent).
- **UI**: `withAppRule(rules, appId, rule)` sets `perApp[appId] = rule` (also `"none"` and the general value);
  `writeRules` skips a key whose draft rule is `undefined` instead of deleting `enforcement`; `applyChanges` the
  same. Reading is unchanged: a missing key is "follows the general rule".

## Complexity Tracking

None.
