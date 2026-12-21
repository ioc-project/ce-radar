# Cognition store

RADAR writes its results to the SCOPE cognition store through the SCOPE API. This page lists what it writes and how to read it back.

## Items

For each session RADAR keeps four items, one per kind. The kind is in the namespace and the key is the session id, unchanged:

| Namespace | Holds |
|-----------|-------|
| `ioc.ce.radar.input` | The detector input built from the session's events. |
| `ioc.ce.radar.state` | The detector's session state, sent back to the detector on the next run. |
| `ioc.ce.radar.output` | The latest detection result (see [Verdicts](verdicts.md)), with RADAR's `name` and `disposition` on each agent (schema `v6`, see [Evaluate](../integration/grpc.md#evaluate)). |
| `ioc.ce.radar.history` | The superseded outputs, newest last. |

The SCOPE cognition store identifies an item by its namespace and key alone and replaces an existing item on a repeated pair, whatever its `ce_id` or metadata. Putting the kind in the namespace and the session in the key gives one item per kind and session, and each run replaces the last. Each item's metadata carries the session id and, when an event has one, the trace id.

The items are written under the CE's `ce_id`. See [Cognition Fabric registration](../integration/cfn.md) for which id that is.

## History

Before a run replaces the `output` item, RADAR appends the old output to `history`. `IOCCE_OUTPUT_HISTORY_LENGTH` (default `10`) bounds it: the oldest entries are dropped first, and `0` turns the history off, so nothing is read or written. The history never changes the outcome of a run: if it cannot be updated, the failure is logged and counted and the run still succeeds.

## State cache and read-back

Session states are held in memory in a least-recently-used cache keyed by session id. `IOCCE_STATE_CACHE_MAX_MIB` (default `256`) bounds the memory, measured as the size of each state's JSON. A state larger than the whole limit is not cached.

**MAS id.** The events carry no MAS (application) id, but the Observe SDK stamps it as `application_id` on the session's `session.start` span. Before writing, the CE reads that span (`GET /api/v1/sessions/{id}/spans?spanTypes=start&limit=1`, with the session id without the `<service name>_` prefix the events add) and writes the id as `metadata.mas_id` and the span's own id as `metadata.span_id` of every item of the session. The answer, including "no id", is kept in a fixed-size least-recently-used cache (`IOCCE_MAS_ID_CACHE_SIZE`, default `1024` sessions), so a session checked recently is not looked up again; a failed lookup is not kept and is retried at the next run. A failed or empty lookup never fails a run: the items are written without `metadata.mas_id` and `metadata.span_id`. A span that exists without an `application_id` still gives `metadata.span_id`.

On a cache miss, for example after a restart, RADAR reads the session's `state` item back from the store and continues from it. If there is no stored state, the session starts from its first round. If the read fails, the run fails and is retried in a later round. A state that cannot be continued is discarded (see [Verdicts](verdicts.md)).

## Inspecting the store

With the full stack running (see [the stack](../operations/stack.md)), two make targets read the store:

```sh
make stack-store-query SESSION_ID=<id>
make stack-store-list
```

`make stack-store-query` shows one session's item. `SESSION_ID` is required. `STORE_ITEM` selects `output` (the default), `input`, `state` or `history`.

`make stack-store-list` lists the sessions that have a non-empty item. `STORE_ITEM` is as above, and `LIST_FORMAT` is `table` (the default) or `json`, which prints the values.

Both accept `SCOPE_URL` and `IOCCE_CE_ID` as optional overrides. `IOCCE_CE_ID` is the `ce_id` to query; by default it is the id CFN issued to the running CE.

The store holds session content, so treat its contents as sensitive. RADAR never logs them.
