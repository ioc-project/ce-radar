# Research: Rename the project to ioc-radar (RADAR)

Method: `git grep` over tracked files, excluding `specs/` and the three submodules (`cognition-fabric`, `ioc-scaling-oxp`, `ioc-governance-security-detections-techniques`). Run on 2026-11-25 against `main` (clean tree).

## Inventory of the old name

| Spelling | Where | Count (approx.) | Action |
|----------|-------|-----------------|--------|
| `ioc-ce-security-detections` (folder, distribution, console script, service, image, hostname, CE name) | project folder, root `docker-compose.yml`, `Makefile`, `.env.example`, `deploy/`, `scripts/bash/`, `.github/workflows/`, `README.md`, `CLAUDE.md`, `uv.lock` | ~45 lines plus the folder itself | Rename to `ioc-radar` |
| `ioc_ce_security_detections` (Python package) | `src/`, ~70 test and source files, `generate_proto.py`, CI coverage flag, README | ~330 lines | Rename to `ioc_radar` |
| `ioc.ce.security-detections[.<kind>]` (store namespace) | `store.py` (via the namespace helper), `stack.sh`, `test-stack.sh`, tests, both READMEs, `CLAUDE.md` | ~30 lines | Rename to `ioc.ce.radar[.<kind>]` (spec FR-014) |
| `IoC CE Security Detections` / `Security Detections (CE)` (prose and API title) | `main.py` FastAPI title, project README title, root README title | 3 lines | RADAR wording (see D6) |
| `ioc-ce-security-detections.v1` (gRPC `details.schema` value) | `grpc_server.py:25`, `test_grpc_servicer.py:73` | 2 lines | Rename to `ioc-radar.v1` (see D3) |
| `ioc-governance-security-detections-techniques` | `.gitmodules`, `deploy/`, `CLAUDE.md`, `pyproject.toml` path dependency | ~15 lines | **Keep**: separate project |
| `ioc-governance-security-detections-ce` | root compose `name:`, `SECURITY.md`, `CONTRIBUTING.md` | 4 lines | **Keep**: repository name (spec assumption) |

Searching for other variants (`ioc ce security`, `IOC_CE`, `IOCCE_` aside) found nothing else. `docs/plans/` has no mentions.

## Decisions

### D1. Move the folder with `git mv`

- **Decision**: `git mv ioc-ce-security-detections ioc-radar`, then rename `src/ioc_ce_security_detections` to `src/ioc_radar` with `git mv`.
- **Rationale**: preserves file history (spec FR-001) and keeps the diff reviewable as renames.
- **Alternatives**: copy and delete (loses history); leave the package name and rename only the folder (would leave 330 lines with the old spelling and fail SC-001).

### D2. Name coupling that must change together

The package metadata name is read at run time: `config.py` calls `metadata.version(DEFAULT_CE_NAME)`, and `DEFAULT_CE_NAME` is also the default CE name sent at registration. The `pyproject.toml` name, the `uv.lock` root entry, the console script, the Dockerfile `--reinstall-package` flag and the `CMD` path (`/app/bin/<name>`) must therefore all become `ioc-radar` in one step, or the version lookup fails at start-up.

- **Decision**: `DEFAULT_CE_NAME = "ioc-radar"`; `IOCCE_CE_HOST` and `IOCCE_CE_NAME` compose defaults become `ioc-radar`; the service name becomes `ioc-radar`.
- **Rationale**: the CE name and host are the project name used as a value, not an interface name. The host is also the Docker DNS name of the service, so `deploy/event-exporter-rules.yaml` callback URLs and the stack tests must change with it.
- **Effect to flag**: the project README documents `(name, version)` as the platform's identity key. A CE that registers as `ioc-radar` is therefore a new CE with a new `ce_id`, not a rename of the old one. Items it writes to the store carry the new `ce_id`. The old registration stays in the platform's list until removed. The upgrade note says so (spec FR-019), and T026 confirms the new registration on a real stack start.

### D3. Rename the gRPC `details.schema` value

`grpc_server.py` returns `details["schema"] = "ioc-ce-security-detections.v1"`. Planning first proposed keeping it as an interface name; the owner decided to rename it.

- **Decision**: `ioc-radar.v1`, with no backward compatibility (spec FR-018).
- **Rationale**: the owner said that interface needs no backward compatibility. The change also removes the last old-name string from code, so the zero-leftover check (D9) needs no allowlist.
- **Alternative**: keep the old value. Rejected by the owner. A consumer that matches the old string must be updated; the contract lists this change.

### D4. Store namespace

`store.py` builds namespaces from one constant, so the code change is a single place plus `stack.sh` (`namespace="ioc.ce.radar.$item"`) and the fixtures and tests that assert it. The legacy base namespace `ioc.ce.security-detections` (fixed keys from before feature 010) was never read and is documented only as history in the project README; that sentence is reworded to name the old namespace as the "old" one. No migration (spec assumption): stored items under the old namespaces are left alone.

### D5. Lock file

`uv.lock` has one occurrence, the root package `name = "ioc-ce-security-detections"` (line 427). Regenerating needs access to the private index, which is not guaranteed on every machine.

- **Decision**: run `uv lock` (credentials from the environment as for image builds). If the index is unreachable, edit that one line and prove consistency with `uv lock --check`, then record which path was used in the PR.
- **Alternatives**: always hand-edit (spec edge case prefers regeneration); skip the check (a stale lock fails `uv sync --frozen` in the image build).

### D6. Documentation wording

- The root README title is the repository name and stays; its first paragraph introduces **RADAR (Rogue Agents Detection, Attribution, and Response)** and says the service is `ioc-radar`.
- The project README title becomes `ioc-radar`, and its first sentence introduces RADAR with the expansion, so the acronym never appears before it is explained (spec FR-006). Headings count as uses. The FastAPI `description` also carries the expansion, since the API docs page is user-visible.
- `CLAUDE.md` is instructions plus documentation: the first mention in the constraints section gets the expansion, and a feature 013 amendment line records the new names. Its auto-generated Tech Stack block is rewritten by the agent-context script.
- `docs/plans/*` has no mentions; no change.
- FastAPI title becomes `IoC RADAR`; it is user-visible text, not prose that needs the expansion.
- A comment in `.env.example` (first use there) carries the expansion.
- Descriptive words that mean the detection function, such as "security detections" in the submodule names, stay.

### D7. CI

The workflow file moves to `.github/workflows/ci.yml` (generic, not named after the project; the owner's decision), with `name: ci`. Its path filters, working directory and `--cov=ioc_radar` change. `lint.yml` and `stale.yml` do not clash with that name. The README table of workflows is updated. A branch-protection rule that requires the old check name is a repository setting outside the tree; the PR description must say so, and the new check is named `ci`.

### D8. Compose, Docker and the stack

- The project folder's compose file `name:` and service become `ioc-radar`; `dockerfile:` path and the root `include` path follow.
- The root compose keeps `name: ioc-governance-security-detections-ce`, so volumes and network keep their names. Image and container names derive from the service name and change, so a stack started before the rename leaves orphans (`…-ioc-ce-security-detections-1`). The quickstart tells operators to run `make stack-down` (with `--remove-orphans`) before updating, and to remove the old image.
- `stack.sh` has the service name in `REQUIRED_SERVICES`, the container filter, `build-ce`, and the namespace; `test-stack.sh` has 13 lines (fixtures, stubs, assertions). They change in lockstep with their expectations; assertions are renamed, not loosened (FR-010).
- No port, profile or setting name changes.

### D9. Verification of "no old name left" (FR-013)

Add the check as a bash test in `test-stack.sh` or a small script under `scripts/bash/` (`check-no-old-name.sh`) that runs `git grep` for the three old spellings, excluding `specs/`, the submodules and the script itself (it has to contain the patterns), with no allowlist. A script keeps the patterns in one place. Wire it into `make`'s existing lint or test target if one exists; otherwise document the command in the quickstart.

### D10. Generated code

`ce_pb2*.py` import with a relative `from . import` and carry no package name, so the move needs no regeneration. `generate_proto.py` has two path strings that change; running it afterwards must produce no diff (T-verify).

## Open items (not blocking)

- Whether the platform tolerates or duplicates a CE registered under a new name (D2): checked on the real stack start, not assumed.
- Whether branch protection names the old CI check (D7): owner action, noted in the PR.
