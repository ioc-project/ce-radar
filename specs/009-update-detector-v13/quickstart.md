# Quickstart: verify the update

1. Pin the submodule at the v13 commit, then rebuild: `cd ioc-ce-security-detections && uv lock && uv sync`.
2. Run the suite: `uv run pytest` (unit, contract, integration; includes the real-package scripted run).
3. Settings: start with `IOCCE_DETECTOR_MODEL=x IOCCE_DETECTOR_MALICIOUS_LEAD=1.1` and no suspicious override; expect exit 2 naming `IOCCE_DETECTOR_MALICIOUS_LEAD` (below the suspicious default 1.25). Set `IOCCE_DETECTOR_THRESHOLD=0.5`; expect start with a "retired setting ignored" notice.
4. Upgrade path: seed the fake OXP store with a `state` item whose `schema_version` is `belief-rogue-detector-state/v12`; run a session; expect `State discarded ... reason=protocol`, a new `state` item and an `output` item.
5. Input: inspect the `input` item written for a session; expect no `options` and no `choice`.
6. Metrics: `curl :PORT/metrics | grep detector_`; expect `detector_verdicts_total` and `detector_state_discards_total`.
7. Image: `ioc-ce-security-detections/scripts/smoke-container.sh`.
