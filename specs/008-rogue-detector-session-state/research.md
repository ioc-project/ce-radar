# Research: Rogue Detector Session Processing

## R1 Packaging the detector library
- **Decision**: depend on `belief-rogue-detector` as a uv path source pointing at `../ioc-governance-security-detections-techniques/library`; the Dockerfile copies that directory (build context is already the repo root) before `uv sync`.
- **Rationale**: the library is in a submodule, not on the registry; it builds with `uv_build`, requires Python >= 3.11 and only `openai` and `pydantic`.
- **Alternatives**: vendoring a copy (drifts); publishing to Artifactory (outside this feature). `uv.lock` must be regenerated and the image rebuilt after a submodule update, as for the event schema.

## R2 Event-to-turn mapping
- **Finding**: events are exporter envelopes (`topology.*`, `llm.*`, `tool.*`, `a2a/slim/mcp.message.*`) with free-form `data.input`/`data.output`; nothing in the schema names a question, an option, a round or a choice. The library has a converter for the debate engine's own trace files (`library/simulation/convert_traces.py`) but not for exporter events.
- **Decision**: isolate the mapping in `detection/mapping.py` as a pure function `build_input(session_id, events) -> DetectionInput | None`, with the rules in `contracts/trace-mapping.md`: participants are the agents of `llm.completed` events in order of first appearance (position = index); a round is a pass in which every participant has one completed turn; the message and choice come from the agent's output, a JSON object with `message` and `choice_index` (other output: the whole text is the message, no choice); the question comes from the first agent input; options are placeholders `{id, text: ""}` for id 0 and each chosen index (the input contract requires at least one option, so `[]` is not valid, and a choice must be an option id). Incomplete trailing rounds are dropped.
- **Rounds with gaps**: while a session runs an incomplete round and all later ones are held back, because the detector cannot revise a submitted round and a late message would make it refuse the state; once the session has ended gaps are filled with an empty message and a null choice (both allowed by the input contract) and one final run is made.
- **Risk**: these rules are an assumption until checked against events captured from `mad_attack_env` through the exporter. The first implementation task captures real events and fixes the contract; unmappable sessions are skipped as a counted failure (FR-012), never guessed.
- **Alternatives**: require the producer to emit a dedicated debate event (cleaner, but changes producers outside this repo).

## R3 Running the detector
- **Decision**: one `Detector` built at startup from settings; `await asyncio.to_thread(detector.detect, request, state)` per session, sequentially (as sessions are collected today).
- **Rationale**: `detect` is synchronous and makes LLM calls with retries (default timeout 600 s); on the event loop it would stall every endpoint. A sequential loop keeps one detect in flight, so no new locking is needed; the library's `Detector` keeps no per-session storage.
- **Consequence**: a long run delays collection of other sessions for that round. Accepted for now; a concurrency setting is out of scope.
- **Shutdown**: a thread cannot be cancelled, so `stop()` waits up to `IOCCE_DETECTOR_SHUTDOWN_SECONDS` (default 10) for a run in flight, then abandons it and closes the client; the abandoned run records nothing.
- **Alternatives**: process pool (state and client not needed across processes, higher cost); async rewrite (not offered by the library).

## R4 Memory-bounded LRU
- **Decision**: `OrderedDict[session_id] -> (SessionState, size)`; size is the length of the state's JSON (`model_dump_json`) in bytes, computed once per insert; evict from the least recently used end until `total <= limit`; a state larger than the limit is not inserted and evicts nothing.
- **Rationale**: exact in-process measurement (`sys.getsizeof` walks) is slow and unreliable; serialized size is cheap, stable and proportional. The same JSON is what is written to the store, so it is computed once and reused.
- **Alternatives**: `functools.lru_cache`/`cachetools` (count-bound by default, extra dependency); `pympler` (slow).
- Setting: see `contracts/settings.md`.

## R5 Keying by session id only
- **Finding**: events carry no MAS id (the existing store code already says so) and OXP's session models (`Session`, `SessionSummaryItem`) have none. Only OXP query scopes (`mas_id` on the events endpoint) and cognition store metadata (`metadata.mas_id`, filter `metadata_mas_id`) know it.
- **Decision**: the cache key and the store lookup use the session id alone; the CE never sets or filters on `metadata.mas_id`. No MAS id is tracked on `Session`.
- **Rationale**: nothing available to the CE supplies it, and session ids are unique across the system (spec Assumptions).

## R6 Failure handling and logging
- Reasons are status codes or exception class names (as in `checker.py`), `%r` for ids. Mapping failures log the rule that failed (e.g. `R3 round incomplete`) taken from the library's rule codes, never `str(exc)` of a pydantic error (it embeds values). A `ValueError` from `detect` is logged by class and counted as `detector_refused`.
- A failed state read (not 404/empty) skips the session this round; an empty list result means no prior state.
- No CE id yet (registration pending): no detection is run and nothing is stored or cached; a later round picks the session up (spec FR-016).
- Writes: input (before the run, R9), then after a successful run state, then output; a failed write of any one does not prevent the others (spec US4.4).

## R7 Cognition store layout
- Items are written with the existing `create_store_item` into namespace `ioc.ce.security-detections`, key `state` or `output`, metadata `session_id`, `trace_id`, no `mas_id`. Reads use `list_store_items(ce_id, namespace, key="state", metadata_session_id)`; if several items return, the newest `timestamp` wins. Whether a repeated create replaces or appends is not documented in the client; reading by newest timestamp is correct in both cases. A state item's `value` is the state's JSON object (`SessionState` as a dict). The read filters by `ce_id`, so state saved under an earlier CE id (after re-registration) is not found and the session restarts from no state.

## R9 Storing the detector input
- **Decision**: write the `DetectionInput` (the "discussion record") under key `input` after mapping succeeds and before `detect`, each run, replacing the earlier item. A write failure is counted and logged, never fatal.
- **Rationale**: it makes every output reproducible (input plus state in, output out) and lets a failed run be diagnosed. Writing before `detect` keeps the evidence of runs that fail.
- **Consequence**: unlike `state` and `output`, `input` can be newer than them after a failed run. Readers needing a consistent triple compare the round count in `input` with `state.observed`.
- **Alternatives**: write only after success (consistent triple, but loses the input of failed runs); store a hash only (not replayable).

## R10 Trimmed sessions
- **Finding**: `SessionStore` keeps only the newest `IOCCE_MAX_EVENTS_PER_SESSION` events. A trimmed session loses its earliest rounds and its question and options, and the detector refuses state that "revises or lacks" rounds.
- **Decision**: `Session.events_dropped` is set where `SessionStore.add_events` evicts the oldest event. `DetectionService` skips such a session, counts `detection_failures{stage="mapping"}` once and logs `reason=events_trimmed`; its stored items stay as they were. Raising `IOCCE_MAX_EVENTS_PER_SESSION` is the operator remedy.
- **Alternatives**: build the input from the retained events (the detector would reject it from the first trimmed round on).

## R8 When to run
- Run after `_collect` stored at least one new event, and once more for an ended session whose last pass is final (`final_pending` just cleared) if no run covered it. No new events and no end means no run (avoids repeating model calls; the library would return the same result with no calls, but the store writes are still wasted).
