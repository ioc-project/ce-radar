# docs/plan

This directory is the **living documentation** and **institutional memory** of this repository. It is maintained by both engineers and AI agents and must always reflect the current state of the project.

## Contents

| File | Purpose |
|------|---------|
| [CONSTITUTION.md](./CONSTITUTION.md) | Governing principles for AI-agentic development in this repo |
| [ARCHITECTURE.md](./ARCHITECTURE.md) | High-level architecture and key design decisions |
| [TESTING.md](./TESTING.md) | Quality gates and test strategy |
| [SKILLS.md](./SKILLS.md) | Skills inventory, conventions, and sourcing guidelines |
| [SPECS.md](./SPECS.md) | Specs and plans conventions |

## Usage

AI agents are expected to read this directory at the start of every session to load project context. The files here are the primary source of truth for:

- What the system is and how it works (`ARCHITECTURE.md`)
- What principles govern development (`CONSTITUTION.md`)
- What "done" means (`TESTING.md`)
- What reusable workflows are available (`SKILLS.md`)
- How specs and plans are structured (`SPECS.md`)

Feature-specific specs live in `specs/<###-feature-name>/`. See [SPECS.md](./SPECS.md) for details.

## Updating These Documents

Update this directory when:

- A new architectural pattern is introduced (update `ARCHITECTURE.md`)
- A governing principle is amended (update `CONSTITUTION.md`, follow amendment process)
- Quality gate thresholds change (update `TESTING.md`)
- A new skill is adopted or deprecated (update `SKILLS.md`)

Changes to `CONSTITUTION.md` require a PR with documented rationale and reviewer approval.
