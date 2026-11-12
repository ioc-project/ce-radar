# Contract: CFN registration (outbound)

`POST {IOCCE_CFN_URL}/api/cognition-engine`, JSON body: `name`, `version`, `ce_type` (always `"DETECTIVE"`), `enforcing_url`, `enforcing_endpoint`, `health_url`, `health_endpoint`, plus `notification_url`/`notification_endpoint` only when enabled. `name` defaults to `ioc-ce-security-detections`, `version` to the installed package version; (name, version) is the fabric's identity key. No `cfn_id`, no `mas_auto_associate`.

| Response | Behavior |
|----------|----------|
| 201 | store `ce_id`, `cfn_id`; log id and status |
| 409 | read `existing_ce_id` (top level or under `detail`); `PATCH {url}/api/cognition-engine/{id}` with the four address fields; 200 stores ids |
| 409 without id, other status, timeout, connect error | log status code or exception class only (no body, no URL credentials); stay unregistered |

Each attempt (POST plus any PATCH) has a total deadline of `IOCCE_CFN_TIMEOUT_SECONDS` (default 10); exceeding it counts as a failure. Never raises into the app. Not attempted when `IOCCE_CFN_URL` is unset.

After a failed first attempt, `reregister_loop` repeats the same request (POST, PATCH on 409) every `IOCCE_CFN_RETRY_INTERVAL_SECONDS` for at most `IOCCE_CFN_RETRY_MAX_ATTEMPTS` attempts, stops at the first success, and logs one error if it gives up.
