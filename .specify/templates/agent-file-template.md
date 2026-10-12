# Project Agents

## Overview

This repository uses **Spec-Driven Development** (SDD). All feature work flows through the speckit command pipeline before any code is written.

See [docs/plans/ARCHITECTURE.md](docs/plans/ARCHITECTURE.md) for the full architecture overview.

## Speckit Workflow

For all feature work, always use these commands in order:

| Step | Command | Purpose |
|------|---------|---------|
| 1. Specify | `/speckit.specify <description>` | Create feature spec from natural language |
| 2. Plan | `/speckit.plan` | Generate implementation plan from spec |
| 3. Tasks | `/speckit.tasks` | Break plan into executable tasks |
| 4. Implement | `/speckit.implement` | Execute tasks to produce code |

Additional commands:

- `/speckit.clarify` — Identify underspecified areas in the spec
- `/speckit.analyze` — Cross-artifact consistency and quality check
- `/speckit.checklist` — Generate a custom quality checklist
- `/speckit.constitution` — View or update the project constitution
- `/speckit.sync-template` — Apply upstream template updates
- `/skills` — Browse and install skills from the Grid catalog

**Never write code for a new feature without completing steps 1–3 above.**

## Key Rules

- All feature specs live in `specs/<###-feature-name>/`
- Read `docs/plans/CONSTITUTION.md` before any implementation
- Never manually edit generated skill files (`.claude/skills/speckit.*/`, `.agents/skills/speckit.*/`) — edit `.specify/templates/commands/` instead
