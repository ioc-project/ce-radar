# Quickstart: Blocking Rule in RADAR's Configuration Items

1. Clean stack: `make stack-clean && make stack-up`.
2. `make stack-store-query STORE_ITEM=config STORE_KEY=default`: `value.enforcement` is
   `{"block_verdicts": ["malicious"]}`.
3. Open `http://localhost:3000/blocking-rules`: General shows Malicious. Pick "Suspicious & malicious", Save.
4. `make stack-mas-onboard`, then `make stack-experiment`; once the session's first detection ran,
   `make stack-store-list STORE_ITEM=config LIST_FORMAT=json`: the application item holds
   `{"block_verdicts": ["suspicious", "malicious"]}`.
5. Restart RADAR (`docker restart ioc-ce-ioc-radar-1`): both rules are unchanged; the log line
   `Stored configuration: status=stored` has no warning.
