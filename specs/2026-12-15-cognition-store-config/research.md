# Research: Cognition Store Configuration

## R1 Where the stored values enter `Settings`
- **Decision**: build `Settings` as today, then `model_copy(update=...)` with the validated stored values before `create_app`; log the resulting values in `log_startup`.
- **Rationale**: every consumer (`SessionStore`, `StateCache`, `MasIdCache`, checker) already reads `Settings` at construction; applying before `create_app` needs no changes to them.
- **Alternatives**: a custom pydantic-settings source ranked first (needs the store before `Settings` exists, a chicken-and-egg with `scope_api_base_url` and `ce_id`); mutating settings live (out of scope).

## R2 Validating stored values
- **Decision**: `ServerConfig` reuses the `Field` constraints of `Settings` (single set of constants shared by both) and validates each field separately so one bad value does not discard the rest.
- **Rationale**: FR-007 needs per-tunable fallback; sharing constraints avoids drift (extend the existing `ci-docs` drift check to the stored subset).
- **Alternatives**: validating the whole object at once (loses valid values).

## R3 Create-if-absent on a store that replaces
- **Decision**: read `(ce_id, namespace, key)`; write only when the list is empty; in-process lock plus "ensured" set.
- **Rationale**: SCOPE replaces on repeated (namespace, key) and offers no conditional write.
- **Alternatives**: always write (would overwrite operator edits, violates FR-010); a CFN-side lock (none exists).

## R4 Store unreachable at start
- **Decision**: start with startup settings; a background task retries the `default` read/publish with the registration retry interval; if it succeeds, an absent `default` is published, and a present one is logged as "will apply at next start". Live apply is out of scope.
- **Rationale**: components capture values at construction; the spec assumes start-time application.
- **Alternatives**: block start until the store answers (violates SC-004); live reload (YAGNI).

## R5 Listing without a session
- **Decision**: make `session_id` optional in `ScopeApi.list_store_items`; config items carry no `session_id` metadata and are listed by `ce_id`, namespace and key only.
- **Rationale**: the existing call always filters `metadata.session_id`, which config items do not have.

## R6 Reserved key and key safety
- **Decision**: MAS ids equal to `default` or empty are skipped with a log line; no other transformation.
- **Rationale**: FR-011; the store takes the key as given elsewhere (session ids).
