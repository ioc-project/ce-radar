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

## Infrastructure and Shell Features

Features that add compose files, Makefile targets and shell scripts but no Python, Go or TypeScript (for example `specs/003-full-stack-compose/`) apply the gates as follows:

| Gate | Applied as |
|------|-----------|
| 2–4 (unit, integration, contract) | `scripts/bash/test-stack.sh` (`make test-stack`): `docker compose config` assertions on the merged stack, rules-file contract checks, and `stack.sh` behaviour against a stubbed `docker` on `PATH` |
| 5 (lint) | `shellcheck` on every script under `scripts/bash/`, and `docker compose config -q` |
| 6 (security) | the repository's Legit secret scan on the PR, plus `gitleaks detect` locally when installed; local `.env` files stay git-ignored |
| 7 (quickstart) | the live scenarios in the feature's `quickstart.md`, run against real Docker |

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
