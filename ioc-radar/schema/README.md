# Event schema

`realtime-client-event.schema.json` is the schema the SCOPE event exporter validates its events
against and the one `POST /callback` validates the exporter's events against. It is **owned by the
SCOPE repository** and copied here unchanged:

- Source: `https://github.com/ioc-project/scope`, path
  `integrations/cognition-fabric/event-exporter/internal/otlp/realtime-client-event.schema.json`
- Copied from commit `6f7bab7df6e0f1f06fa9146b6d97b086f5435acc` (Apache-2.0, like the repository).

Do not edit it here. `scripts/bash/check-schema-drift.sh` (the `schema-drift` workflow, on pull
requests and twice a week) fails when the file differs from the `main` branch of that repository. To
update: copy the new file over this one, change the commit above, and review the callback tests.
