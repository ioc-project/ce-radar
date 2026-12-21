# Contract: configuration items (delta)

Extends `specs/2026-12-15-cognition-store-config/contracts/store-config-items.md`. The value of both item kinds is
described by `frontend/spec/radar-config.schema.yaml`, the one contract for RADAR and the detection UI.

```json
{ "namespace": "ioc.ce.radar.config", "key": "default",
  "value": { "enforcement": { "block_verdicts": ["malicious"] }, "...": "nine tunables" } }

{ "namespace": "ioc.ce.radar.config", "key": "<mas_id>", "metadata": { "mas_id": "<mas_id>" },
  "value": { "enforcement": { "block_verdicts": ["malicious"] }, "...": "seven tunables" } }
```

| Writer | `default.enforcement` | `<mas_id>.enforcement` |
|--------|-----------------------|------------------------|
| RADAR | only when absent: `["malicious"]` | at item creation only: copy of `default`'s usable rule, else `["malicious"]` |
| UI (Save) | the general rule picked | the app rule picked, always explicit; never removed |

Readers: the UI reads both (a missing app key = follows `default`); RADAR reads `default`'s only to copy it.
