# Project Context

## Speckit Workflow

This project uses **Spec-Driven Development**. For all feature work, always use these commands in order:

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

<!-- SPECKIT:BEGIN -->
## Tech Stack (auto-generated from plan.md)

- Markdown (GitHub-flavored)
- None (static file consumed by GitHub)
- markdownlint-cli2 (already configured in repo), manual GitHub rendering validation
- GitHub (web UI + CLI)
- Template repo configuration file
- Must render correctly in GitHub's Markdown renderer; checkboxes must be interactive; HTML comments must be invisible in rendered view
- 1 file, ~60-80 lines of Markdown
<!-- SPECKIT:END -->
