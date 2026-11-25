# Quickstart: Verify the Migration

Run from the repository root unless a folder is named. Registry credentials for `oxp-client` are needed as before (`UV_INDEX_OUTSHIFT_PYPI_*`, `.env` or `~/.netrc`).

## 0. Before the move (once, to get the golden result)

1. Run the current detector over the recorded session with the scripted model and save the detection result and state JSON as fixtures (`ioc-radar/tests/belief_rogue_detector/golden/`). The same test must pass unchanged after the move (SC-002).
2. Note the current coverage number and the list of strict-mypy findings for the detector tree (research R4, R6).

## 1. Fresh clone has no techniques submodule (US1, US3)

```bash
git clone --recurse-submodules <repo> fresh && cd fresh
git submodule status                       # only cognition-fabric and ioc-scaling-oxp
test ! -e ioc-governance-security-detections-techniques && echo "absent"
scripts/bash/check-no-old-name.sh          # no output, exit 0
```

## 2. RADAR installs, checks and tests without it (US1)

```bash
cd ioc-radar
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest --cov=ioc_radar --cov-fail-under=80
python -c "import ioc_radar.belief_rogue_detector as d; print(d.__version__)"
python -c "import belief_rogue_detector" 2>&1 | grep -q ModuleNotFoundError && echo "old name gone"
```

Expected: all pass; the detector's moved tests are part of the run; the golden test is byte-equal.

## 3. Image builds and runs (US1)

```bash
docker build -f ioc-radar/Dockerfile \
  --secret id=ARTIFACTORY_USERNAME,env=ARTIFACTORY_USERNAME \
  --secret id=ARTIFACTORY_PASSWORD,env=ARTIFACTORY_PASSWORD -t ioc-radar:test .
ioc-radar/scripts/smoke-container.sh
docker run --rm --entrypoint /app/bin/python ioc-radar:test \
  -c "from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig; print('ok')"
```

## 4. Attack environment (US2)

```bash
(cd mad_attack_env && uv sync --frozen && uv run pytest)
scripts/bash/test-stack.sh                 # updated fixtures pass
make stack-up && make stack-experiment      # long run; real model calls
curl -s http://localhost:${IOCCE_PORT:-9100}/metrics | grep callback_events_total
```

## 5. The reference check fails when it should (US3)

```bash
echo "ioc-governance-security-detections-techniques" >> README.md
scripts/bash/check-no-old-name.sh; echo "exit=$?"    # prints README.md:<n>, exit=1
git checkout README.md
```

## 6. Existing clone update (SC-007)

Follow `docs/migrations/014-absorb-detector-attack-env.md` on a clone that still has the old submodule; it should end with no leftover folder and a clean `git status`.
