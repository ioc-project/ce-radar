# PR notes: rename the project to ioc-radar (RADAR)

Draft text for the pull request description (the PR is not opened).

## What changed

- The project `ioc-ce-security-detections` is now `ioc-radar` (folder, distribution, console script, Python package `ioc_radar`, compose service and hostname, default CE name and host, image). Moves use `git mv`, so history follows the files.
- Cognition store namespaces are now `ioc.ce.radar.{input,state,output,history}`; keys are unchanged.
- The gRPC `details.schema` value is now `ioc-radar.v1` (no backward compatibility, as decided).
- The CI workflow is now the generic `.github/workflows/ci.yml` (`name: ci`).
- `deploy/`, `scripts/`, the root compose file, `Makefile`, `.env.example`, both READMEs and `CLAUDE.md` follow. Documentation introduces RADAR (Rogue Agents Detection, Attribution, and Response) at first use.
- New `scripts/bash/check-no-old-name.sh` fails if a tracked file outside `specs/` and the submodules uses the previous name. The README's stale `ci.yaml` placeholder row was removed because it would be confused with `ci.yml`.
- Kept: the `IOCCE_` prefix, `ioc.ce.v1.CognitionEngine`, CE type `DETECTIVE`, the techniques submodule name, the repository name. Specs 001-012 are untouched.

## Needs the owner

- Repository settings: a branch-protection rule that requires the old check name must be changed to `ci`.
- Consumers of the old store namespaces and of the old `details.schema` string must update; nothing is migrated.
- The CE registers as `ioc-radar`, which is a new CE with a new `ce_id` (the platform keys a CE by name and version). The old registration, if any, stays listed until removed.
- Operators: stop the stack before updating and check a local `.env` for `IOCCE_CE_HOST` / `IOCCE_CE_NAME` (steps in `specs/013-rename-to-ioc-radar/quickstart.md`).

## Verification

| Check | Before | After |
|-------|--------|-------|
| Project tests (`pytest --cov`) | 718 passed, 1 skipped, 95% | 719 passed, 1 skipped, 95% (one new test: previous namespaces are never read or written) |
| `scripts/bash/test-stack.sh` | 231 passed | 231 passed |
| `make ci` | n/a | passes (existing yamllint warnings in untouched files) |
| `check-no-old-name.sh` | 308 matches | no matches |
| `uv lock` | n/a | regenerated, one-line diff (root package name) |
| Container build and `smoke-container.sh` | n/a | passes |
| gitleaks on the repo files | n/a | no leaks |
| Real stack start | n/a | partial: see below |

Not verified: `make stack-up` exited 2 after about 58 s because Compose 5.7.0 `up --wait` aborts when a one-shot init container exits (`ioc-scale-oxp-rabbitmq-init exited (0)`). The required services, including `ioc-radar`, were running and healthy afterwards, the CE registered, and the store query used the new namespace. Whether this also happens on `main` was not tested. `make stack-experiment` was not run (it spends model credits), and `pip-audit` was not run (dependencies are unchanged; CI runs it). `ruff format --check` flags 5 files that are also unformatted on `main`.
