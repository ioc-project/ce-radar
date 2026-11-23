# Quickstart: verify per-session items

1. Tests: `cd ioc-ce-security-detections && uv run pytest` (the fake store replaces on `(namespace, key)`; three sessions keep nine items).
2. Helper tests: `scripts/bash/test-stack.sh test_60`.
3. On the stack: run two short experiments (`make stack-experiment` with a short config), wait for both detector runs, then:
   - `make stack-store-query SESSION_ID=<first>` shows the first session's `output` (it used to be gone).
   - `make stack-store-query SESSION_ID=<second> STORE_ITEM=input` shows the second session's input.
   - `make stack-store-query SESSION_ID=unknown` says nothing is stored for that session and shows no other item.
4. Restart: recreate the CE container, run the first session's next round (or another run), and confirm the debug log shows `State lookup: … source=store`.
5. Store check: `curl -G "$OXP/api/v1/cognition-store/store"` with `--data-urlencode namespace=ioc.ce.security-detections.output` lists one item per session, keyed by session id; the same for `.input` and `.state`.
