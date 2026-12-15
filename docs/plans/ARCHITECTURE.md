# Architecture

## Overview

This directory is configured for **agentic-era software development**. It provides the foundational structure, tool configurations, and institutional memory that enable AI coding agents (Claude Code, Cursor, Codex, etc.) to operate at high autonomy levels (Level 6+) without per-step human guidance.

## Repository Layout

```text
.
├── docs/
│   ├── (topic folders)          # Documentation site pages (built with mkdocs.yml, published by .github/workflows/docs.yml together with the interactive demo from interactive-demo/ at /demo/)
│   └── plans/                   # Living documentation (this directory)
│       ├── ARCHITECTURE.md      # This file
│       ├── CHANGELOG.md         # Version history
│       ├── CONSTITUTION.md      # Governing principles for AI development
│       ├── TESTING.md           # Quality gates and test strategy
│       ├── SPECS.md             # Specs and plans conventions
│       └── VERSIONING.md        # How downstream repos track and apply updates
├── specs/                       # Per-feature specifications (spec-kit)
│   └── <###-feature-name>/
│       ├── spec.md              # Feature specification (PRD)
│       ├── plan.md              # Implementation plan
│       ├── research.md          # Technical research notes
│       ├── data-model.md        # Data model definitions
│       ├── contracts/           # API and interface contracts
│       ├── quickstart.md        # Validation scenarios
│       └── tasks.md             # Executable task list
│
├── .specify/                    # Spec-kit source of truth (edit here)
│   ├── memory/
│   │   └── constitution.md      # Symlink → docs/plans/CONSTITUTION.md
│   ├── templates/               # Spec-kit document templates
│   │   ├── constitution-template.md
│   │   ├── spec-template.md
│   │   ├── plan-template.md
│   │   ├── tasks-template.md
│   │   └── commands/            # ★ CANONICAL skill/command templates — edit ONLY here
│   │       ├── specify.md
│   │       ├── plan.md
│   │       ├── tasks.md
│   │       ├── implement.md
│   │       ├── constitution.md
│
└── CODEOWNERS                   # Code ownership definitions
```

## Runtime Components: the experiment service

The full-stack environment generates test traffic with `mad_attack_env/`. Besides its command line, it has a long-lived HTTP
service (`mad_attack_env/experiment_service/`, feature 024) that starts experiments by name and runs each as the CLI in a child
process, so the service and the command line behave the same. It reports readiness on `/ready`, accepts one run at a time,
protects start, cancel and artifact download with a bearer token, and runs in a read-only container with tmpfs scratch space and no
mounted folders, the shape a governed platform (the enforcement proxy) can enroll. In the stack it is the Compose service
`mad-attack-env`, started on demand by `make stack-experiment`, which also copies the artifacts out. Spec:
`specs/024-experiment-http-service/`.

## Key Architectural Decisions

### 1. Specification-First (Spec-Driven Development)

Specifications live in `specs/<###-feature-name>/` and are the source of truth. Code is the output — not the source. This follows the [Spec-Driven Development](https://github.com/github/spec-kit/blob/main/spec-driven.md) methodology from GitHub's spec-kit.

**Implication**: Before any code is written, a `spec.md` must exist. Before implementation begins, a `plan.md` and `tasks.md` must exist.

### 2. Tool-Agnostic AI Configuration (Generate, Don't Copy)

Agent configurations are provided for all major AI tools from a **single source of truth**: `.specify/templates/commands/*.md`.

### 3. Institutional Memory in `docs/plans/`

The `docs/plans/` directory is the persistent memory of the project. It is maintained by both humans and AI agents. Key properties:

- Always reflects the current state of architecture and decisions
- Referenced by agent tool configurations to load context on demand
- Version-controlled alongside code

### 4. Skills as Reusable Institutional Knowledge

Skills (in `.claude/skills/` and `.agents/skills/`) encode workflows that agents execute repeatedly. They bundle:

- Step-by-step procedures (e.g., `/speckit.specify`, `/speckit.plan`)
- Organizational standards (e.g., commit conventions, branch naming)
- Tool integrations (e.g., MCP server usage patterns)

Skills implement the [agentskills.io specification](https://agentskills.io/specification).

### 5. Progressive Autonomy

The architecture is designed to scale from Level 1 (Tab Complete) to Level 7 (Background Agents) without restructuring, following [The 8 Levels of Agentic Engineering](https://www.bassimeledath.com/blog/levels-of-agentic-engineering) by Bassim Eledath and [Harness Engineering](https://openai.com/index/harness-engineering/) by OpenAI. Each level adds capability without removing human oversight mechanisms:

- **Levels 1–3** (Tab Complete, Agent IDE, Context Engineering): Humans review all code; agents assist
- **Levels 4–5** (Compounding Engineering, MCP and Skills): Agents generate; humans review outputs and architecture
- **Levels 6–7** (Harness Engineering, Background Agents): Agents complete work units; humans define outcomes and approve work

## Data Flow: Spec to Code

```text
Engineer/PM idea
      │
      ▼
/speckit.specify <description>
      │ creates
      ▼
specs/<###>/spec.md  ←── constitution + skills provide constraints
      │
      ▼
/speckit.plan <tech choices>
      │ creates
      ▼
specs/<###>/plan.md
specs/<###>/research.md
specs/<###>/data-model.md
specs/<###>/contracts/
      │
      ▼
/speckit.tasks
      │ creates
      ▼
specs/<###>/tasks.md  ──► parallelizable task groups marked [P]
      │
      ▼
/speckit.implement
      │ executes
      ▼
Source code + tests  ──► CI quality gates (TESTING.md)
      │ passes
      ▼
Pull Request  ──► Engineer review against spec acceptance criteria
```

## Quality Gates

See [TESTING.md](./TESTING.md) for the complete quality gate definitions. At minimum:

- All tests defined in `specs/<###>/quickstart.md` pass
- Code coverage meets thresholds defined in TESTING.md
- Linting passes per language rules in `.claude/skills/` (Python, Go, TypeScript)
- No secrets detected in committed code

## Related Documents

- [CONSTITUTION.md](./CONSTITUTION.md) — Governing principles
- [TESTING.md](./TESTING.md) — Quality gates
- [SPECS.md](./SPECS.md) — Specs and plans conventions
- [GitHub Spec Kit](https://github.com/github/spec-kit) — Upstream SDD framework
- [agentskills.io](https://agentskills.io/specification) — Skills standard
