# Research: Blocking Rule in RADAR's Configuration Items

## R1 Where `enforcement` lives in the service

- **Decision**: a separate field handled in `store_config.py` (`parse_enforcement`, `DEFAULT_ENFORCEMENT`), not a
  field of `ServerConfig` / `ApplicationConfig`.
- **Rationale**: those models mirror `Settings` tunables (they feed `Settings.model_copy` and the
  `make ci-docs` drift check, which requires their fields to equal the documented tunables). The rule is not a
  setting and has no environment variable.
- **Alternatives**: a field on both models (breaks the "stored tunables = settings" invariant and the drift check);
  a new module (YAGNI: two functions and a constant).

## R2 Starting value and ownership of `default`'s rule

- **Decision**: `{"block_verdicts": ["malicious"]}`, written only when the key is absent; never rewritten.
- **Rationale**: user decision; the page then reads a rule on a fresh stack (SC-001), and only the page changes it.
- **Alternatives**: a setting `IOCCE_ENFORCEMENT_BLOCK_VERDICTS` (declined by the user; no other consumer).

## R3 Unusable stored rule

- **Decision**: count it as an unusable field: the item is not rewritten, the log names `enforcement` only; an app
  created meanwhile gets `["malicious"]`.
- **Rationale**: same rule as for unusable tunables (FR-002, existing behaviour of `plan_default`): never replace
  operator content silently.

## R4 Application rule: copy, not reference

- **Decision**: copy `default`'s rule into the new item (user choice B).
- **Consequence**: a later change of the general rule reaches only applications created afterwards; the page shows
  existing applications with their own rule.
- **Alternatives**: `enforcement: null` meaning "follows default" (declined).

## R5 One contract for both writers

- **Decision**: keep `frontend/spec/radar-config.schema.yaml` as the single contract; a service unit test loads it
  (repo-relative path) and validates what `plan_default` and the registrar write.
- **Rationale**: SC-004 without copying the schema; `jsonschema` is a runtime dependency and `pyyaml` a dev one.
- **Alternatives**: a copy under `ioc-radar/` (drift); a schema generated from pydantic (the UI owns the shape too).

## R6 UI never removes the key

- **Decision**: `withAppRule` always stores the picked rule; `writeRules` / `applyChanges` ignore an `undefined`
  draft rule.
- **Rationale**: FR-006; with copies at creation there is no "inherit" left to express, except for items written
  before this feature, which keep being read as "follows the general rule" (FR-007).
