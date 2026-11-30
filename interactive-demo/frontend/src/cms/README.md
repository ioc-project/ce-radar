# Frontend CMS content

The demo frontend reads its catalog content through `cmsRepository` in `src/cms/repository.ts`.

## Content ownership

- `src/content/applications.json`: application records.
- `src/content/mad-reports.json` supplies the AI Decision Team and AI Law Team trace catalog
  and investigation data. Regenerate it from `frontend/` with
  `python3 scripts/build-mad-reports.py ../preload_artifacts/demo_release_v1_20261126/`.

A trace is “Not analyzed” until the presenter starts its investigation
(`cms/investigationRuns.ts`, kept in the browser and cleared by Start again). The result
comes from the matching final checkpoint. Both teams' Analyze History uses the saved results for every round.

React Query reads the catalog through the repository. Starting an investigation records the demo run in this browser and reveals the matching saved assessment.
