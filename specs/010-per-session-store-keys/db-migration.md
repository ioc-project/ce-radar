# Store layout migration: per-session keys

The cognition store belongs to OXP; the CE owns no database. See [data-model.md](data-model.md).

**Required migration**: none. No schema, index or backfill: the table already allows any namespace and key (both free text); the new namespaces are created by the first write.

**Coexistence**: items in the base namespace `ioc.ce.security-detections` under the old fixed keys (`input`, `state`, `output`, one each, the last writer's) stay in the store; the new namespaces differ, so they are never touched. The new CE never reads, writes or deletes them (FR-005), so they are inert. There is no per-item delete in the API, so they stay until the store is cleared by its operator (the stack's `make stack-clean` removes the volumes).

**Effect on running sessions at upgrade**: a session whose saved state was only under the old `state` key has no item in `ioc.ce.security-detections.state`, so its next run starts from its whole trace and then saves state under the new key. Nothing is lost that the old layout still held reliably.

**Rollback**: deploy the previous CE. It reads and writes the fixed keys again; the per-session items stay in their new namespaces and are ignored by it. Items written by the previous CE would replace the old fixed items as before.

**Consumers outside this repository** that read `key=output` must switch to the namespace `ioc.ce.security-detections.output` with the session id as key; this is a breaking change to the store layout, stated in the README and the contract.
