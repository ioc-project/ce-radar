# Outshift Agentic Era Software Development Constitution

## Core Principles

### I. Specifications as the Source of Truth

All development begins with a specification. Code serves the specification — not the other way around. The `docs/plans/` directory is the canonical source of intent, architecture, and design. Agents may generate and evolve code freely; they must not contradict a ratified specification without an amendment.

- Every feature starts as a specification in `specs/<###-feature-name>/spec.md`
- PRD-level decisions are captured in `docs/plans/` and reviewed by engineers
- Code is regenerated from specifications; outdated code is replaced, not patched

### II. Agentic-First Development

AI agents are first-class contributors. Engineering workflows are designed to minimize unnecessary human intervention in mechanical code production while preserving human judgment for architecture, ethics, and business logic.

- New repos are initialized with AI tool configurations (`.claude/`, `.cursor/`, `.codex/`)
- Skills, rules, and prompts encode institutional knowledge so agents operate autonomously
- Plans are stored in `docs/plans/` and tracked for active agent execution
- Background agents are expected to complete work units without per-step guidance

### III. Skills over Ad-Hoc Prompts

Reusable, versioned skills replace one-off prompts. Skills encapsulate organizational best practices, tool integrations, and workflow patterns. They are the mechanism by which institutional knowledge is shared across projects.

- Skills MUST implement the [agentskills.io specification](https://agentskills.io/specification)
- Public skills from registries are security-scanned before adoption
- Project-specific skills live in `.claude/skills/` and `.agents/skills/` (universal discovery path)
- Skills may bundle scripts and data; scripts must be auditable

### IV. Test-First Quality Gates (NON-NEGOTIABLE)

No production code ships without passing its defined quality gates. Tests are derived from specifications, not written after implementation.

- Acceptance criteria in specs become automated test scenarios
- `docs/plans/TESTING.md` defines the minimum quality gates for this repository
- Red-Green-Refactor cycle is enforced: tests fail first, then implementation follows
- CI must gate on all quality criteria defined in TESTING.md

### V. Structured Documentation

Every repository maintains a living `docs/` directory that agents and engineers both read and write. Documentation is not optional; it is the memory of the system.

- `docs/plans/ARCHITECTURE.md` — high-level architecture, always current
- `docs/plans/TESTING.md` — quality gates and test strategy
- `docs/plans/SKILLS.md` — skills inventory and usage guidelines
- `docs/plans/SPECS.md` — specs and plans conventions
- `specs/<feature>/` — per-feature specs, plans, tasks, contracts

### VI. Security and Compliance by Default

Security is not a phase; it is a constraint woven into every specification and skill.

- Skills sourced externally are reviewed for supply chain risks before use
- No secrets in source; environment injection via approved mechanisms only
- Every skill that carries scripts is audited and version-pinned
- OWASP Top 10 mitigations are standard requirements in all web-facing specs

### VII. Simplicity and Avoiding Over-Engineering

Implement exactly what the specification requires — no more.

- [YAGNI](https://martinfowler.com/bliki/Yagni.html) — "You Aren't Gonna Need It" (Ron Jeffries, Extreme Programming) applies to both engineers and agents
- [Rule of Three](https://en.wikipedia.org/wiki/Rule_of_three_(computer_programming)) — tolerate duplication until the third occurrence, then refactor (Don Roberts, via Martin Fowler's *[Refactoring](https://martinfowler.com/books/refactoring.html)*, 1999)
- [Dead Code](https://martinfowler.com/bliki/DeadCode.html) is deleted, not commented out (Martin Fowler's *[Refactoring](https://martinfowler.com/books/refactoring.html)*) — version control is the safety net

## Development Workflow

### Branching and Commits

- Branch naming: `<type>/<description>` where `<type>` matches the Conventional Commits verb (e.g., `feat/add-auth`, `fix/null-pointer`, `docs/update-architecture`)
- [Conventional Commits](https://www.conventionalcommits.org/) required on all commits
- Types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `perf`, `build`, `ci`
- Format: `<type>(<optional scope>): <description>`
- DCO sign-off required: `Signed-off-by: <Name> <email>`

### Spec-Driven Workflow

1. **Specify**: Run `/speckit.specify <description>` to create `specs/<###>/spec.md`
2. **Plan**: Run `/speckit.plan <tech choices>` to produce `specs/<###>/plan.md`
3. **Tasks**: Run `/speckit.tasks` to produce `specs/<###>/tasks.md`
4. **Implement**: Run `/speckit.implement` to execute tasks against the plan
5. **Review**: Engineer reviews generated code against spec acceptance criteria

### Agent Autonomy Levels

Based on [The 8 Levels of Agentic Engineering](https://www.bassimeledath.com/blog/levels-of-agentic-engineering) by Bassim Eledath and [Harness Engineering](https://openai.com/index/harness-engineering/) by OpenAI.

| Level | Name | Description | Human Role |
|-------|------|-------------|------------|
| 1 | Tab Complete | AI suggests next character inputs | Reviews every change |
| 2 | Agent IDE | User chats with AI assistant for changes | Reviews most changes |
| 3 | Context Engineering | Optimize prompts to AI coding tools | Reviews architecture |
| 4 | Compounding Engineering | Add update prompt feedback loop | Reviews outputs |
| 5 | MCP and Skills | Give coding tool access to live systems | Reviews incidents |
| 6 | Harness Engineering | Add live data to update feedback loop | Works on the system |
| 7 | Background Agents | Enable agents to get and complete work autonomously | Approves work units |

**Target**: New projects start at Level 6. This constitution and its supporting docs enable that baseline.

## Governance

This Constitution supersedes all other per-repo conventions unless explicitly overridden in a project-specific `docs/plans/CONSTITUTION.md` with documented rationale.

Amendments require:

1. A specification describing the change and its rationale
2. Review and approval via PR
3. Migration plan for existing agents and configurations

All PRs must verify constitutional compliance. Complexity violations must be justified in the PR description.

**Version**: 0.0.1 | **Ratified**: 2026-03-16 | **Last Amended**: 2026-03-16
