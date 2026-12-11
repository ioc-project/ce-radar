# Tasks: Optional enforcement proxy in the full-stack environment

**Input**: `/specs/021-enforcement-proxy-stack/` (spec.md, plan.md, research.md, data-model.md, contracts/, quickstart.md)
**Prerequisites**: plan.md, spec.md
**Tests**: Requested by the spec (FR-012) and the constitution (test-first): config-level cases in `scripts/bash/test-stack.sh` and the drift self-test are written before the code they cover and must fail first.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 start with proxy, US2 default off, US3 identities, US4 stop/clean, US5 drift

## Phase 1: Setup and open verifications

- [x] T001 DECISION GATE (with T002; if either fails, T015, T016 and T024 change): verify against the running platform (`make stack-up`, then a plaintext gRPC probe of `ioc-scale-cfn-svc:9003` from a container on the stack network) that CFN serves the enforcement endpoint on 9003; record the result in `specs/021-enforcement-proxy-stack/research.md` R3. If it does not, stop and run `/speckit.clarify` (the default address becomes a required setting, FR-005) — RESULT: statically confirmed by the platform's own `.env.example` (`CF_ENFORCEMENT_ADDRESS=ioc-scale-cfn-svc:9003`, plaintext true); live probe moves to T018
- [x] T002 DECISION GATE: verify with the upstream launcher in a scratch checkout of `ioc-project/enforcement-proxy` that `identities.yaml` with `workspace: default`, `mas_id: ""` and `workloads: []` is accepted and the runtime stays inactive; and read the MAS declaration format (`deploy/mad_attack_env/*.yaml`, `scripts/bash/stack.sh mas-onboard`) for a field that names a Compose service; record in `research.md` R8 — RESULT: empty `mas_id` is rejected; default is `mas_id: ioc-ce`, `workloads: []` (research.md R8). The MAS-to-service field is still to be read when T023 starts
- [x] T003 Pick the upstream commit to vendor (`gh api repos/ioc-project/enforcement-proxy/commits/main --jq .sha`) and note it for T006 — `39d6e87fa8a9a988896a00ed19b3ae8ed460d84f` (main on 2026-12-11)

---

## Phase 2: Foundational (blocks every story)

- [x] T004 Add the failing smoke cases in `scripts/bash/test-stack.sh` for the vendored set: all files listed in `deploy/enforcement-proxy.lock` exist, `deploy/enforcement-proxy.lock` has `source=`, `commit=`, `template=`, `files:`
- [x] T005 [P] Add failing self-test cases in `scripts/bash/test-check-compose-drift.sh`: second lock matches (rc 0), one altered proxy file (rc 1, names the file), missing proxy lock entry file (rc 2), proxy template block altered (rc 1)
- [x] T006 Vendor from upstream at the commit of T003, byte for byte, into `deploy/enforcement-proxy/` with upstream relative paths: `deployments/compose/enforcement-proxy-runtime/{compose.yaml,integration.env.sample,identities.yaml.sample}`, `scripts/lib/{enforcement-images.sh,literal_dotenv.py}`, `scripts/runtime/{run-enforcement-proxy-runtime.sh,adapter_controller.py}`; write `deploy/enforcement-proxy.lock` (`source=https://github.com/ioc-project/enforcement-proxy`, `commit=`, `template=deployments/compose/enforcement-proxy-runtime/integration.env.sample`, `prefix=deploy/enforcement-proxy/`, `files:` list of upstream paths); keep the launcher executable — done at upstream `39d6e87`
- [x] T007 Extend `scripts/bash/check-compose-drift.sh` to also read `deploy/enforcement-proxy.lock` (fetch from the `ioc-project/enforcement-proxy` main raw base, overridable by `COMPOSE_UPSTREAM_BASE_PROXY`; map upstream path to `prefix` + path locally; compare the proxy block of `.env.example` between `# BEGIN enforcement-proxy integration.env.sample` and `# END ...`), update its header and update instructions; make T004 and T005 pass
- [x] T008 [P] Make the license-header, old-name and lint checks skip the files of `deploy/enforcement-proxy.lock` and `deploy/enforcement-proxy/`: `scripts/bash/check-license-headers.sh`, `scripts/bash/check-no-old-name.sh`, their self-tests `scripts/bash/test-check-license-headers.sh` and `scripts/bash/test-check-no-old-name.sh`, and the linter ignore files under `.github/linters/`; add self-test cases in `test-check-license-headers.sh` and `test-check-no-old-name.sh`: a file listed in `deploy/enforcement-proxy.lock` with no license header, and one containing the previous project name, both pass; the same content in an unlisted file fails — also `Makefile` (VENDORED) and `.github/workflows/lint.yml`
- [x] T009 Add to `.gitignore`: `identities.yaml`, `.ioc-runtime/`

**Checkpoint**: vendored set present and guarded; `make ci` drift, license and name checks pass.

---

## Phase 3: User Story 2 - Default off, stack unchanged (P1)

**Goal**: with the proxy off, nothing changes. **Independent test**: rendered config and `stack-up` flow are as before.

- [x] T010 [US2] Add a failing case in `scripts/bash/test-stack.sh`: with `IOCCE_ENFORCEMENT_PROXY` unset or `false`, `docker compose config` output is identical to a golden rendering (`tests/golden/stack-config.proxy-off.yaml`, committed, generated once from `main` in a `git worktree` with the template settings and refreshed only by a deliberate change), no `enforcement`/`envoy`/`operator` service appears, and no proxy setting is required (SC-001, FR-002) — golden at `tests/golden/stack-config.proxy-off.yaml` (test `test_p32`)
- [x] T011 [US2] Add the repo-local switch `IOCCE_ENFORCEMENT_PROXY=false` with a comment at the top of `.env.example` (above the platform block, outside the proxy block); `stack.sh` reads it with `setting_value`, rejects any value other than `true`/`false`, and takes no proxy branch when `false` (`scripts/bash/stack.sh`)

---

## Phase 4: User Story 1 - Start the stack with the proxy (P1) MVP

**Goal**: `make stack-up` with the switch on starts a qualified proxy. **Independent test**: services healthy; missing prerequisites named before anything starts.

- [x] T012 [US1] Add failing config-level cases in `scripts/bash/test-stack.sh` (no stack needed, with a stub `docker` and stub launcher via `PATH`): enabled with every prerequisite → the launcher is invoked once with `up` and the expected `COMPOSE_FILE`, `COMPOSE_PROJECT_NAME`, `COMPOSE_ENV_FILES`, `RUNTIME_ENV`; enabled with each of these missing → non-zero exit, the item named, no `docker compose up` run: a required proxy setting empty, a selected image absent (local) , `python3`, `identities.yaml`, `OPENSHELL_*` set, `RUNTIME_ADAPTER` not `envoy`, a published port in use (FR-008, SC-003); and a stub launcher that exits non-zero after the wait: `stack-up` exits non-zero, prints the launcher's reason plus `proxy not qualified within RUNTIME_WAIT_TIMEOUT`, and leaves the platform running — tests `test_p33`..`test_p39`
- [x] T013 [US1] (revised 2026-12-11) Proxy settings live in `.env.proxy.example` (switch, upstream block verbatim between markers, this stack's values after it), not in `.env.example`: every platform service reads all of `.env`, so proxy keys there changed the rendered stack (FR-002). `deploy/enforcement-proxy.lock` has `settings=.env.proxy.example`; the drift check reads the block there; `.env.proxy` is git-ignored
- [x] T014 [US1] In `scripts/bash/stack.sh` add `check_proxy` (preflight, run only when enabled, before any container starts): checks of T012, one `error:` line per missing item, naming how to fix; for `RUNTIME_IMAGES=local` check the selected images with `docker image inspect`, for `pull` check registry reachability by `docker manifest inspect` of one image
- [x] T015 [US1] (superseded by research R3, 2026-12-11) No generated runtime env: `RUNTIME_ENV` is `.env`, the platform block's `CF_ENFORCEMENT_*` values win because they come after the proxy block
- [x] T016 [US1] In `scripts/bash/stack.sh` `up`: after the platform is ready and when enabled, run `deploy/enforcement-proxy/scripts/runtime/run-enforcement-proxy-runtime.sh up` from the repo root with `RUNTIME_ENV`, `COMPOSE_FILE`, `COMPOSE_PROJECT_NAME=ioc-ce`, `COMPOSE_ENV_FILES=.env`, `RUNTIME_WAIT_TIMEOUT`; never set `DEV_BUILD` and never call `build`; report ready only when it exits 0 (FR-009, FR-015); make T012 pass
- [x] T017 [P] [US1] Update `scripts/bash/stack.sh` `stack-setup` to list the proxy values to fill when the switch is on, never printing a value; extend its case in `scripts/bash/test-stack.sh` — setup creates `.env.proxy` and `identities.yaml` and prints a hint
- [ ] T018 [US1] Run the stack once with the proxy on (images pulled) on Docker Desktop macOS, record in `quickstart.md` what was observed (services, ready time), fix findings in the files above — RUN LIVE by the user, partly: it found two defects, both fixed (missing vendored `native_storage.py`, test `test_p30b`; an empty workload list never becomes Active upstream, so no launcher `up` without a workload). After the fixes `make stack-up` succeeds with the default identity file, pulls the images and retires the earlier enrollment. Not yet exercised live: an enrollment WITH a workload (needs an onboarded MAS and a mapped service). Done instead: the vendored launcher `doctor` accepted this stack as its context (project `ioc-ce`, `.env.proxy`, `identities.yaml`). Still to verify live: images pull, qualification, the 9003 probe, `stack-clean` removing the controller volume

**Checkpoint**: US1 and US2 together are the MVP.

---

## Phase 5: User Story 4 - Stop and clean (P2)

**Independent test**: after `stack-down` no proxy container runs; after `stack-clean` no proxy volume or state root remains.

- [x] T019 [US4] Add failing cases in `scripts/bash/test-stack.sh` (stub launcher): enabled `down` → launcher `down` runs before `docker compose down`, state kept; `clean` → launcher `down`, then the two named volumes `sidecar-plugin`, `traceparent-wasm` (project-prefixed) and `.ioc-runtime/` removed; disabled → neither runs; a failing launcher `down` does not skip the stack's own `down` (it is reported at the end)
- [x] T020 [US4] Implement in `scripts/bash/stack.sh` the `down` and `clean` branches of T019; make T019 pass (FR-010, SC-004)

---

## Phase 6: User Story 3 - Identities (P2)

**Independent test**: default accepted, proxy starts with nothing enrolled; generator writes only returned IDs and this stack's services, refuses safely otherwise.

- [x] T021 [P] [US3] Create `deploy/enforcement-proxy-identities.default.yaml` (license header, `workspace: default`, `mas_id: ioc-ce`, `workloads: []`, no `REPLACE_*`); `stack-setup` copies it to the git-ignored `identities.yaml` when missing (FR-016); add a case in `scripts/bash/test-stack.sh`: file created, never overwritten, no `REPLACE_` text
- [x] T022 [US3] Write failing cases first in a new `scripts/bash/test-stack-proxy-identities.sh` (management API stubbed with `httpx`-free `python3 -m http.server` fixtures or a stub `curl`): onboarded MAS with services of this stack → file lists exactly those with returned IDs; no MAS → rc≠0, default untouched, reason printed; MAS with no matching service → same; hand-edited file → refused unless `FORCE=1`; workspace other than `default` handled per upstream rule; no ID is ever invented — tests `test_p50`..`test_p52` in `scripts/bash/test-stack.sh` (no separate test file; the generator is `stack.sh proxy-identities`)
- [x] T023 [US3] Implement `scripts/bash/stack-proxy-identities.sh` (Bash 3.2, license header; reads `MGMT_URL`, `WORKSPACE_ID` like `stack.sh mas-onboard`; maps declared agents and MCP servers to services of `docker compose config --services`; uses the mapping field or the `SERVICES=` fallback found in T002); add Makefile target `stack-proxy-identities` with help text and `.PHONY`; make T022 pass (FR-017) — implemented as `stack.sh proxy-identities` (not a separate script); input is the explicit `WORKLOADS` mapping (research R10)
- [x] T024 [US3] (after T016) Make `stack.sh up` print the nothing-enrolled notice and the two commands to run (`make stack-mas-onboard`, `make stack-proxy-identities`) when the identity file has no workloads; add the case to `scripts/bash/test-stack.sh`

---

## Phase 7: User Story 5 - Drift (P3)

Mostly delivered in Phase 2 (T005, T007). Remaining:

- [x] T025 [US5] Extend `.github/workflows/schema-drift.yml` `compose-drift` job so it fetches both upstreams (no new secret; public repositories) and keep the twice-weekly schedule; extend `ci-compose` in `Makefile` and `.PHONY` if a new check target is added — `schema-drift.yml` paths and job name; `ci-compose` already runs the one script
- [x] T026 [P] [US5] Document the re-copy procedure for the proxy files next to the platform one in `docs/migrations/021-enforcement-proxy-stack.md` (source commit, file mapping, how to update)

---

## Phase 8: Polish and cross-cutting

- [x] T027 [P] Docs: stack guide page and `docs/configuration/index.md` (switch, image policy `pull|local`, how to build local images from an upstream checkout outside this repo, identity flow, what is not supported: OpenShell, Kubernetes, building here, `mad_attack_env` on the host); `make ci-docs` must pass; add the proxy section to the site nav in `mkdocs.yml` if a new page is created — `docs/operations/stack.md` and a pointer in `docs/getting-started/full-stack.md`; `docs/configuration/index.md` is unchanged on purpose (it documents the CE settings, the proxy settings are stack settings)
- [x] T028 [P] Update `CLAUDE.md` project constraints with a feature 021 line (vendored set and lock, switch, generated runtime env, no build, identities flow) and `.env.example` header comments — `CLAUDE.md`
- [ ] T029 Run `make ci`, `scripts/bash/test-stack.sh`, `scripts/bash/test-stack-proxy-identities.sh`, `scripts/bash/test-check-compose-drift.sh`, shellcheck; fix findings — PARTLY: `test-stack.sh` (452), drift, license-header and old-name self-tests pass; `ci-license`, `ci-docs`, `ci-md`, `ci-yaml`, `docs-build` pass; shellcheck clean on the new code; `ci-compose` not green because the platform files already differ from `cognition-fabric` main (not touched here); `ci-py`, `ci-json`, the other test targets not run
- [ ] T030 Walk `quickstart.md` end to end on a clean clone: off → on → off → on in one clone, each step bringing the stack up and down cleanly with data kept (edge case: enabled after the stack already ran without it); confirm SC-001 to SC-006 and record the result in `quickstart.md` — NOT RUN (needs the live stack)

---

## Dependencies and order

- Phase 1 (T001–T003) first; T001 can end the feature if it fails.
- Phase 2 blocks all stories. T004/T005 (tests) before T006/T007; T008 and T009 parallel with them.
- US2 (T010–T011) before US1 because US1 builds on the switch; US1 (T012–T018) is the MVP together with US2.
- US4 (T019–T020) needs T016. US3 (T021–T024): T021 needs only Phase 2; T022–T024 need T016 and T002.
- US5 closes after Phase 2. Polish last.

## Parallel examples

- Phase 2: T005 ‖ T008 ‖ T009 after T004.
- US1: T017 ‖ T013 (different files) after T012.
- US3: T021 ‖ T022 (different files).
- Polish: T027 ‖ T028 ‖ T026.

## Implementation strategy

MVP = Phases 1–4 (switch, vendored files, preflight, start through the launcher, default off intact). Then US4 (clean stop), US3 (identities), US5 (CI), polish. Each phase ends with its tests passing and `make ci` green.

## Summary

30 tasks: Setup 3, Foundational 6, US2 2, US1 7, US4 2, US3 4, US5 2, Polish 4.
