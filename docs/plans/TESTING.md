# Testing and Quality Gates

## Philosophy

Tests are derived from specifications, not written after implementation. Every acceptance criterion in a `spec.md` becomes an automated test scenario. The `quickstart.md` in each feature spec captures the key validation scenarios that gate release.

Quality gates are enforced by CI and must pass before any PR merges.

## Quality Gate Definitions

### Gate 1: Specification Completeness (Pre-Implementation)

Before implementation begins, verify:

- [ ] `specs/<###>/spec.md` exists with no `[NEEDS CLARIFICATION]` markers
- [ ] All acceptance criteria are testable and unambiguous
- [ ] `specs/<###>/plan.md` exists and has passed constitutional review
- [ ] `specs/<###>/tasks.md` exists with dependency-ordered tasks

### Gate 2: Unit Tests

- **Coverage threshold**: ≥ 80% line coverage on new code
- **Scope**: All public functions and methods
- **Framework** (by language):
  - Python: `pytest` with `pytest-cov`
  - Go: `go test ./...` with `-cover`
  - TypeScript: `jest` or `vitest` with `--coverage`
- **Location**: `tests/unit/` mirroring source structure

### Gate 3: Integration Tests

Required for:

- New library/service contracts
- Changes to inter-service communication
- Shared schema modifications
- Any change touching `contracts/` in a spec

- **Framework**: Same as unit tests per language
- **Location**: `tests/integration/`
- **Environment**: Must run in CI with mocked external dependencies

### Gate 4: Contract Tests

For any feature that defines API contracts (`specs/<###>/contracts/`):

- [ ] Contract tests exist that validate all endpoints/events defined in `contracts/`
- [ ] Contract tests run against the actual implementation (not just mocks)

### Gate 5: Linting and Static Analysis

- **Python**: `ruff` (formatting + linting), `mypy` (type checking)
- **Go**: `golangci-lint` with project-standard config
- **TypeScript**: `eslint` + `prettier`
- Zero warnings policy on new code; existing warnings may be suppressed with justification

### Gate 6: Security Scanning

- No secrets detected: `gitleaks` or equivalent in CI
- Dependency vulnerability scan: `pip-audit` (Python), `govulncheck` (Go), `npm audit` (TS)
- OWASP Top 10 review for web-facing features (manual or automated)

### Gate 7: Quickstart Validation

From `specs/<###>/quickstart.md`:

- [ ] All key validation scenarios pass manually or via automated E2E tests
- [ ] Performance goals stated in `plan.md` are met (benchmarks run if applicable)

## Test Organization

```text
tests/
├── unit/                  # Unit tests (Gate 2)
│   └── <mirrors src/ structure>
├── integration/           # Integration tests (Gate 3)
└── contract/              # Contract tests (Gate 4)
```

## CI Pipeline Requirements

Every PR must run:

1. Linting (Gate 5)
2. Unit tests + coverage report (Gate 2)
3. Integration tests (Gate 3, where applicable)
4. Security scan (Gate 6)
5. Contract tests (Gate 4, where applicable)

Failed gates block merge. No exceptions without documented justification in the PR.

## Gates added by feature 014

| Gate | Where | What it protects |
|------|-------|------------------|
| Golden equivalence | `ioc-radar/tests/integration/test_golden_equivalence.py`, fixtures in `ioc-radar/tests/belief_rogue_detector/golden/` | The detector's results and saved state are byte-equal to what it produced before it moved into this repository; any change to a prompt, score, verdict or state field fails it |
| Saved-state compatibility | `ioc-radar/tests/integration/test_state_compat.py` | A state saved by earlier code is resumed, and a state of an earlier protocol is discarded |
| Detector suite | `ioc-radar/tests/belief_rogue_detector/` | The detector's own tests run in the normal RADAR run (`uv run pytest` in `ioc-radar/`) under the 80% coverage floor |
| Attack environment CI job | `.github/workflows/ci.yml` (`attack-env`) | `ruff` and `pytest` for `mad_attack_env/` |
| Reference check and its self-test | `scripts/bash/check-no-old-name.sh`, `scripts/bash/test-check-no-old-name.sh` | No tracked file outside `specs/`, `docs/migrations/` and the vendored platform files (`deploy/cognition-fabric.lock`) uses the previous project name or points at the removed techniques repository |
| Compose drift check and its self-test | `scripts/bash/check-compose-drift.sh`, `scripts/bash/test-check-compose-drift.sh` | The vendored platform files and the platform block of `.env.example` equal `ioc-project/cognition-fabric` `main`; no key defined twice in `.env.example`; needs the network; run by `make ci` and the `compose-drift` job of `schema-drift.yml` |
| License header check and its self-test | `scripts/bash/check-license-headers.sh`, `scripts/bash/test-check-license-headers.sh` | Every tracked, non-empty `.py`, `.sh`, `.yml` and `.yaml` file has `Copyright (c)` and `SPDX-License-Identifier` in its first 4 lines; run by `make ci` and the `license-headers` CI job |

## Gates added by feature 017

| Gate | Where | What it protects |
|------|-------|------------------|
| Strict documentation build and interactive demo build | `make docs-build` (docs only), `make site-build` and `scripts/docs/build-site.sh`, `.github/workflows/docs.yml` (`check` on pull requests, `build` on `main`) | The interactive demo (`interactive-demo/`) builds and is merged under `/demo/`, with no external script or stylesheet and with every docs link to the demo matching `site_url`; the documentation site builds with no broken link, unknown anchor, missing include or page missing from the navigation |
| Configuration reference check and its self-test | `scripts/bash/check-config-reference.sh`, `scripts/docs/check-config-reference.py`, `scripts/bash/test-check-config-reference.sh` | `docs/configuration/index.md` lists exactly the `IOCCE_*` settings `ioc_radar.config.Settings` reads; offline once `ioc-radar` is synced; run by `make ci-docs` (part of `make ci`) and `docs.yml` |

## Gates added by feature 019

| Gate | Where | What it protects |
|------|-------|------------------|
| Combined-site build self-test | `scripts/bash/test-build-site.sh` (run by `docs.yml`) | `scripts/docs/build-site.sh` puts the docs at the root and the demo under `demo/`, drops the demo's `CNAME` and `404.html`, and fails on a missing demo index, an external reference in the built demo or a docs link to the demo that does not match `site_url` |

## Agentic Testing Considerations

When AI agents implement code:

- Agents are instructed to write tests before implementation (TDD)
- The Red-Green-Refactor cycle is enforced via the `/speckit.implement` command
- Agents must not mark tasks complete if tests are failing
- Coverage reports are fed back into the agent context for self-correction

## Definitions

| Term | Definition |
|------|-----------|
| **Unit test** | Tests a single function/method in isolation with mocked dependencies |
| **Integration test** | Tests multiple components together, with external services mocked at the network boundary |
| **Contract test** | Validates that an implementation conforms to the API/event contract defined in specs |
| **Quality gate** | A mandatory check that must pass before code progresses to the next stage |
| **Acceptance criterion** | A testable condition from a spec that defines "done" for a requirement |
