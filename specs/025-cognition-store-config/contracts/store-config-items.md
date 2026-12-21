# Contract: configuration items in the cognition store

Consumed and produced through the SCOPE cognition store API (`POST`/`GET` store items); no new HTTP endpoint on RADAR.

## Item shape

```json
{
  "ce_id": "<UUID issued by CFN>",
  "namespace": "ioc.ce.radar.config",
  "key": "default | <mas_id>",
  "value": { "check_interval_seconds": 30.0, "...": "see data-model.md" },
  "metadata": { "mas_id": "<mas_id>" }
}
```

`metadata.mas_id` is present only on per-application items. `value` holds only the fields listed in `data-model.md`.

## Behaviour

- **Read at start**: `GET` by `ce_id`, `namespace`, `key=default`; empty list = absent; the newest item wins on a tie as in `store._newest`.
- **Write**: `POST` replaces by (namespace, key); RADAR writes `default` only when absent or incomplete, and a MAS id entry only when absent.
- **Operators** may edit either kind by writing the same (namespace, key); `default` is applied at next start, application entries are not yet consumed.
