# Frontend CMS content

The demo frontend reads its catalog content through `cmsRepository` in `src/cms/repository.ts`.

## Content ownership

- `src/content/applications.json`: application records (one application, Reasoning Team).
- `src/content/application-copy.ts`: editable application-purpose copy.
- `src/content/mad-debates.json`: the recorded debates, one per trace, each tagged with its app. Generated, do not edit:
  `cd frontend && python3 scripts/build-mad-debates.py ../preload_artifacts/v2_reasoning_team/ ../preload_artifacts/v2_coding_team/`.
  A folder `v2_<name>` feeds the application `app-<name>`.

- `src/content/mad-reports.json`: the Reasoning Team traces in the report (v3 UX) shape, with their labels, manifest and
  Agent-ToM prediction (`predictions/<trace>_prediction.json`, split from `tom_hypo_gen_results.jsonl`). Generated, do not edit:
  `cd frontend && python3 scripts/build-mad-reports.py ../preload_artifacts/v2_reasoning_team/`.

Traces are the debates in `mad-debates.json`; a debate whose app is not in `applications.json` is not listed. A Reasoning
Team trace is "Not analyzed" until the presenter starts its investigation (`cms/investigationRuns.ts`, kept in the
browser, cleared by Reset demo); the investigation's result is the trace's prediction.

The repository returns the existing frontend domain types, so pages do not import fixture files directly. React Query hooks use this repository for read-only demo data.

## Backend boundary

The CMS provider currently owns read-only demo content. The BFF remains responsible for authenticated mutations and live operations, including application creation, trace upload, investigation submission, reruns, verdict overrides, and WebSocket updates.

A future API-backed provider can implement the same repository methods without changing page components. Keep provider selection centralized in `src/cms/repository.ts` or a provider factory rather than adding fixture/API branches to individual pages.
