# Tasks: Vendor the Cognition Fabric platform definition

**Input**: `/specs/016-vendor-cognition-fabric-compose/` (spec.md, plan.md, research.md, data-model.md, contracts/, quickstart.md)
**Tests**: requested by the plan (test-first gates): the drift check self-test and the re-pointed stack tests are written before the code they cover. Existing assertions are re-pointed, never loosened.
**Format**: `- [ ] ID [P] [Story] Description with path`

## Phase 1: Setup

- [x] T001 Back up `cognition-fabric/.env` if present (copy outside the repository) and record the source commit with `git -C cognition-fabric rev-parse HEAD` (expect `36ffa6d89c053cd07b3c87d1f6b729a114751d6f`)
- [x] T002 Build the file list: `git -C cognition-fabric ls-files deploy` minus `deploy/Makefile`, `deploy/README.md`, `deploy/.gitignore`, `deploy/enforcement/**` (research R2); confirm each mount and build source of `cognition-fabric/deploy/docker-compose.yml` is in it

## Phase 2: Foundational (blocks all stories)

- [x] T003 Copy the listed files byte-identical from `cognition-fabric/deploy/` into `deploy/` (same relative paths); keep `deploy/docker-compose.cf-overrides.yml`, `deploy/event-exporter-rules.yaml`, `deploy/mad_attack_env/` untouched
- [x] T004 Write `deploy/cognition-fabric.lock` per `contracts/lock-file.md` (source, commit, template, `files:` list from T002)
- [x] T005 Add `deploy/.secrets` to `.gitignore` (the copied compose mounts `./.secrets`)
- [x] T006 Make `scripts/bash/check-license-headers.sh` skip the files listed in `deploy/cognition-fabric.lock` (verbatim upstream, so not editable; five lack a header: `deploy/otel-collector-config.yaml`, `deploy/scripts/{ensure-databases,init-multi-db,init-scope-clickhouse,init-scope-rabbitmq}.sh`); add a self-test case in `scripts/bash/test-check-license-headers.sh` (locked file without header passes, unlocked file without header still fails; write it first, red)
- [x] T015 Merge the templates in `.env.example`: repo-local keys on top, then upstream `cognition-fabric/.env.example` verbatim between `# BEGIN cognition-fabric .env.example` and `# END cognition-fabric .env.example`; update the header comment; verify no duplicate keys and no credential values (`sort | uniq -d` on keys)
- [x] T028 Make `scripts/bash/check-no-old-name.sh` skip the locked files (upstream mentions `oxp` in `deploy/docker-compose.yml` and `deploy/docker-db/README.md`; the copy is not ours to rename) and replace its `:!cognition-fabric` pathspec; add self-test cases in `scripts/bash/test-check-no-old-name.sh` (write first, red): a locked file with the old name passes, an unlocked one fails
- [x] T029 Exclude the locked files from the lint scope: `YAML_FILES` and `MD_FILES` in `Makefile` and `FILTER_REGEX_EXCLUDE` in `.github/workflows/lint.yml` (keep the two in sync, as their comments require); run `make ci` once to confirm nothing else in the copy fails

**Checkpoint**: vendored files exist; submodule still present for comparison.

## Phase 3: User Story 1 - Start the stack without a submodule (P1)

**Independent test**: fresh clone, `make stack-setup`, `make stack-up`; `git submodule status` empty.

- [x] T007 [US1] Re-point `test-stack.sh` first (red): fixtures create `deploy/docker-compose.yml` instead of `cognition-fabric/deploy/docker-compose.yml`; the "submodule missing" cases (about lines 485-535) become "vendored file missing" cases naming `deploy/docker-compose.yml`; keep every assertion's intent in `scripts/bash/test-stack.sh`
- [x] T008 [US1] In `docker-compose.yml`, change the `include` path to `deploy/docker-compose.yml` plus `deploy/docker-compose.cf-overrides.yml`, and `env_file` to `.env` only; update the header comment
- [x] T009 [US1] In `deploy/docker-compose.cf-overrides.yml`, re-point the header comment (paths now resolve against `deploy/`, the same directory as the repo's own files); keep `EVENT_EXPORTER_CONFIG_FILE` absolute in `scripts/bash/stack.sh`
- [x] T010 [US1] In `scripts/bash/stack.sh`: drop `SUBMODULE_FILES` and `check_submodules` (replace by a check that `deploy/docker-compose.yml` exists, same fail-fast style, naming the path); `mkdir -p deploy/.secrets`; update comments; print a notice when a leftover `cognition-fabric/` directory exists
- [x] T011 [US1] Remove the submodule: `git submodule deinit -f cognition-fabric`, `git rm -f cognition-fabric`, remove `.git/modules/cognition-fabric`, confirm `.gitmodules` is gone or empty and `git submodule status` prints nothing
- [x] T012 [US1] (after T015 in Foundational) Run `scripts/bash/test-stack.sh` and `docker compose --env-file .env.example config` (green); confirm `REQUIRED_SERVICES` are all present in the merged config
- [x] T013 [US1] Add a "Vendored platform files" section to the repository `README.md` (source, commit, mapping upstream `deploy/X` to `deploy/X`, excluded files, "changed only by re-copying") and remove the submodule rows and text from `README.md`

## Phase 4: User Story 2 - One settings file (P1)

**Independent test**: `make stack-setup` creates `.env` from the merged template, never overwrites, lists keys to fill in; no duplicate keys.

- [x] T014 [US2] Re-point settings tests first (red) in `scripts/bash/test-stack.sh`: one settings file `.env`; required keys listed as `.env: OPENAI_API_KEY` etc.; the "CF `.env` is an unmodified copy" case becomes "`.env` equals the template"; custom content survives; add a duplicate-key assertion for `.env.example`; add a case that a leftover `cognition-fabric/.env` is not read or modified
- [x] T016 [US2] In `scripts/bash/stack.sh`, collapse `SETTINGS_FILES` to the single `.env|.env.example|OPENAI_API_KEY AI_GATEWAY_API_KEY AI_GATEWAY_BASE_URL NEXTAUTH_SECRET` line; update `setup` and the missing/placeholder key reporting (messages say `.env: KEY`)
- [x] T017 [US2] Write `docs/migrations/016-vendor-cognition-fabric-compose.md`: what changed, file mapping, back up `cognition-fabric/.env` first, copy into `.env` only the keys you changed from the template defaults, delete the leftover `cognition-fabric/` directory afterwards (the commit does not remove untracked files, and other clones keep their own `.git/modules/cognition-fabric` until they run `git submodule deinit -f cognition-fabric` or delete it), rollback; link it from `README.md` (replace the "Migrating from the old layout" steps that name `cognition-fabric/.env`)
- [x] T018 [US2] Run `scripts/bash/test-stack.sh` (green)

## Phase 5: User Story 3 - Drift check (P2)

**Independent test**: unchanged copy passes; one planted edit fails and names the file; unreachable upstream exits 2.

- [x] T019 [P] [US3] Write `scripts/bash/test-check-compose-drift.sh` first (red; model on `test-check-schema-drift.sh`, license header, Bash 3.2): temp upstream directory served through `COMPOSE_UPSTREAM_BASE=file://...`; cases: equal (0), edited vendored file (1, names the file), edited template block (1), missing vendored file (2), missing upstream file (2), empty upstream file (2), malformed lock (2)
- [x] T020 [US3] Write `scripts/bash/check-compose-drift.sh` per `contracts/check-compose-drift.md`: read `deploy/cognition-fabric.lock`, fetch each file and the upstream template with `curl -fsS --retry 3 --max-time 30`, `cmp` files, compare the BEGIN/END block of `.env.example` with the upstream template, print `diff -u` and the update steps, exit 0/1/2; make both scripts executable; shellcheck clean
- [x] T021 [US3] Run the self-test (green), then `scripts/bash/check-compose-drift.sh` against real upstream `main`; if upstream `main` has moved past the recorded commit, report the difference to the user instead of changing the copy silently
- [x] T022 [P] [US3] In `Makefile`, add `compose-drift` next to the schema drift target (runs the self-test, then the check), add it to `.PHONY`, with a comment that it needs the network and is not part of `ci`
- [x] T023 [US3] In `.github/workflows/schema-drift.yml`, add job `compose-drift` (same runner group and steps pattern: checkout, self-test, check), add `deploy/cognition-fabric.lock`, `.env.example` and the two scripts to the `pull_request` path filters (the locked files are covered through the lock file; not `deploy/**`, which also holds `mad_attack_env/`), update the header comment; keep the existing schedule `17 6 * * 1,4`

## Phase 6: Polish and cross-cutting

- [x] T024 Update `CLAUDE.md` "Project Constraints": platform from the vendored `deploy/docker-compose.yml` (lock file, drift check), one `.env`, replace "submodule tracked files never edited" with "vendored files change only by re-copying; `check-compose-drift.sh` enforces it"; fix the Full-stack environment line and the feature-013 line that mention the submodule (the auto-generated Tech Stack block stays as the script wrote it)
- [x] T025 [P] Update `docs/plans/ARCHITECTURE.md` and `.env.example` header text if they mention `cognition-fabric/` as a submodule
- [x] T026 Run the checks: `make ci`, `scripts/bash/check-no-old-name.sh`, `scripts/bash/check-license-headers.sh`, `scripts/bash/test-check-license-headers.sh`, `scripts/bash/test-check-no-old-name.sh`, `shellcheck` on the new and changed scripts, `scripts/bash/test-stack.sh`, `make compose-drift`; grep tracked files outside `specs/` and `docs/migrations/` for `cognition-fabric/` used as a path or submodule (must be none except the vendoring notes)
- [x] T027 Fresh-clone check per `quickstart.md`: clone to a temporary directory without `--recurse-submodules`, `make stack-setup` (creates `.env`), `docker compose config` succeeds, `git submodule status` empty; record the result in `docs/migrations/016-vendor-cognition-fabric-compose.md`

## Dependencies

- Phase 1 then Phase 2 then everything else (the Foundational IDs T028 and T029 were added after review and run after T006).
- Foundational now includes T015 (merged template), T006 (license skip), T028 (old-name skip) and T029 (lint scope): the repository checks must pass with the copy in place before any story starts. T006, T028 and T029 need T004 (the lock file).
- US1 and US2 both edit `stack.sh` and `test-stack.sh`: do US1 first, then US2 (not parallel). US3 needs only Phase 2, so T019 can start after Phase 2.
- Within a story, the test task comes first and is red before the implementation.
- T011 (removing the submodule) comes after T003 to T010 so the copy can be compared with the submodule until then; run `diff -r` of the listed files against `cognition-fabric/deploy/` before T011.

## Parallel examples

- After Phase 2: T019 (write the drift self-test) with T007 (re-point stack tests).
- T022 with T023 (different files) once T020 exists.
- T024 with T025 in Polish.

## Implementation strategy

MVP is US1 plus US2: the vendored compose reads the root `.env` (`../.env`), so the stack cannot start from the copy until the template is merged. Do US1 and US2 as one reviewable series (T015 is Foundational, so it precedes T012), then US3. Commit per phase using Conventional Commits (`feat(stack): ...`, `ci: ...`).

## Counts

29 tasks: Setup 2, Foundational 8 (T003-T006, T015, T028, T029; T015 moved here), US1 7, US2 4, US3 5, Polish 4 (T024-T027). Parallel markers: T019, T022, T025.
