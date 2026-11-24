# Quickstart: verify the output history

1. Tests: `cd ioc-ce-security-detections && uv run pytest` (multi-round, truncation, disabled and failure scenarios against the replace-on-`(namespace, key)` fake store).
2. Helper tests: `scripts/bash/test-stack.sh test_60`.
3. On the stack, with `IOCCE_OUTPUT_HISTORY_LENGTH=3` in the CE env file, run an experiment long enough for at least three detector runs of one session, then:
   - `make stack-store-query SESSION_ID=<id>` shows the newest result (`output`).
   - `make stack-store-query SESSION_ID=<id> STORE_ITEM=history` shows an array of the earlier results, oldest first, at most 3.
   - `make stack-store-query SESSION_ID=unknown STORE_ITEM=history` says nothing is stored.
4. Set `IOCCE_OUTPUT_HISTORY_LENGTH=0`, restart the CE, run another round: the stored history does not change.
5. `curl -s localhost:<ce port>/metrics | grep store` shows the `key="history"` series with success and failure outcomes.
