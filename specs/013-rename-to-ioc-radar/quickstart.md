# Quickstart: Rename the project to ioc-radar (RADAR)

## Upgrading an existing checkout

1. **Before** pulling the rename, stop the stack you have: `make stack-down`. Containers started under the old service name are not stopped by the renamed compose files, and would keep the ports.
2. Pull the change. Git moves the folder. If a stale `ioc-ce-security-detections/` directory is left behind (it holds untracked files such as `.venv`), remove it: `rm -rf ioc-ce-security-detections`.
3. Remove leftovers from the old name: `docker ps -a --filter "name=ioc-ce-security-detections"` should list nothing (`docker rm -f` any that remain), and `docker image ls | grep ioc-ce-security-detections` may list the old image to remove with `docker rmi`.
4. Your `.env` needs no change unless it sets `IOCCE_CE_HOST` or `IOCCE_CE_NAME` to the old name. Check by key without printing values: `grep -c '^IOCCE_CE_HOST=' .env`. If it is set, change it to `ioc-radar` or delete the line to take the new default; an old hostname would make the platform call a host that no longer exists.
5. `make stack-up`.
6. The CE registers with the platform under the name `ioc-radar`. The platform identifies a CE by name and version, so this is a new CE with a new `ce_id` (FR-019), and items written from now on carry it. The old registration stays listed until you remove that stale entry or run `make stack-clean` for a fresh database.
7. Results already in the cognition store under `ioc.ce.security-detections.*` are no longer read. Sessions that were running restart from their events; readers of the store use `ioc.ce.radar.*` with the same keys.

Local development: `cd ioc-radar && uv sync && uv run ioc-radar`; tests with `uv run pytest --cov=ioc_radar`.

## Verifying the rename

```bash
scripts/bash/check-no-old-name.sh                       # no output, exit 0 (no exceptions)
git diff --stat origin/main -- specs/00* specs/010* specs/011* specs/012*   # no changes to earlier specs
(cd ioc-radar && uv run pytest --cov=ioc_radar --cov-fail-under=80)         # same tests as before, all passing
make ci                                                 # markdown, yaml, python and json lint
make test-stack                                         # stack smoke tests with the new names
docker compose --env-file .env.example config --services | grep -x ioc-radar
make stack-up && make stack-store-query SESSION_ID=<id> # queries ioc.ce.radar.output
git submodule status                                    # unchanged
```

Acronym check: in each current document, the first `RADAR` is followed by "Rogue Agents Detection, Attribution, and Response".
`git grep -n -w RADAR -- '*.md' ':!specs'` lists the places to look at.
