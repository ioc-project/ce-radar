#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""One detection pass for a session: events -> record -> detector -> cognition store.

The detector call is synchronous and reaches an LLM, so it runs in a worker thread. A failure
only affects its own session: reasons are rule codes, status codes or class names, and message,
question and explanation text is never logged or put in metrics.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal, Protocol, TypeVar
from uuid import UUID

from ioc_radar.belief_rogue_detector.contracts.input_trace import RoundInput
from ioc_radar.config import Settings
from ioc_radar.detection.cache import StateCache, state_size
from ioc_radar.detection.mapping import MappingError, agent_names, build_input
from ioc_radar.disposition import OutputSignals, judged_round
from ioc_radar.mas_id import MasIdCache, StartSpan
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi
from ioc_radar.sessions import SessionLimits
from ioc_radar.store import (
    HISTORY_KEY,
    INPUT_KEY,
    STATE_KEY,
    STORE_KEY,
    append_history,
    build_item,
    read_item,
    read_state_item,
    trace_id_from,
    write_item,
)
from ioc_radar.store_config import DEFAULT_ENFORCEMENT, ApplicationConfigRegistrar

logger = logging.getLogger(__name__)

T = TypeVar("T")

STATE_SCHEMA_VERSION = "belief-rogue-detector-stream-state/v1"

# ok: ran and every write succeeded; skipped: nothing to do (not a failure);
# failed: a failure at some stage, so the session is tried again in a later round.
Outcome = Literal["ok", "skipped", "failed"]


class Detect(Protocol):
    """The part of ``ioc_radar.belief_rogue_detector.Detector`` the CE uses."""

    @property
    def config(self) -> Any: ...

    def detect(self, request: RoundInput, state: Any = None) -> Any: ...


class DetectionService:
    def __init__(
        self,
        detector: Detect,
        settings: Settings,
        metrics: Metrics,
        cache: StateCache,
        ce_id: Callable[[], str | None],
        mas_ids: MasIdCache | None = None,
        app_config: ApplicationConfigRegistrar | None = None,
        signals: OutputSignals | None = None,
    ) -> None:
        self._signals = signals
        self._detector = detector
        self._settings = settings
        self._metrics = metrics
        self._cache = cache
        self._mas_ids = mas_ids or MasIdCache(
            settings.mas_id_cache_size, settings.check_timeout_seconds
        )
        # Read at each run, so an id obtained later takes effect at once.
        self._ce_id = ce_id
        self._app_config = app_config
        self._warned_no_ce_id = False
        self._running: asyncio.Future[Any] | None = None

    async def run(
        self,
        client: ScopeApi,
        session_id: str,
        events: Sequence[dict[str, Any]],
        *,
        ended: bool,
        limits: SessionLimits | None = None,
    ) -> Outcome:
        """Run the detector over every completed round of ``events`` (all of the session's).

        ``limits`` hold the session's block rule; without them the server-wide one applies."""
        ce_id = self._ce_id()
        if ce_id is None:
            if not self._warned_no_ce_id:
                self._warned_no_ce_id = True
                logger.warning("no CFN-issued CE id; detection is not run")
            return "skipped"
        try:
            UUID(ce_id)
        except ValueError:
            logger.warning("Detection skipped: session=%r reason=CE id is not a UUID", session_id)
            self._metrics.record_store(False, key=STORE_KEY)
            return "skipped"
        try:
            rounds = build_input(session_id, events, session_ended=ended)
        except MappingError as exc:
            return self._failed(session_id, "mapping", exc.rule)
        if not rounds:
            logger.debug(
                "Detection skipped: session=%r reason=no complete round yet events=%d",
                session_id,
                len(events),
            )
            return "skipped"
        logger.debug(
            "Detection input built: session=%r events=%d rounds=%d participants=%d ended=%s",
            session_id,
            len(events),
            len(rounds),
            len(rounds[-1].turns),
            ended,
        )
        trace_id = trace_id_from(events)
        start_span = await self._mas_ids.resolve(client, session_id, events)
        await self._ensure_application_config(client, ce_id, start_span)

        state = self._cache.get(session_id)
        source = "cache"
        if state is None:
            read = await read_state_item(client, self._settings, ce_id, session_id)
            if read.reason is not None:
                return self._failed(session_id, "state_read", read.reason)
            state = read.value  # None: no state stored, the session starts here
            source = "store" if state is not None else "none"
        logger.debug("State lookup: session=%r source=%s", session_id, source)
        reason = self._discard_reason(state)
        if reason is not None:
            # The detector cannot continue this state (an earlier protocol, or saved under
            # another configuration); the session starts over from the whole trace.
            self._cache.discard(session_id)
            self._metrics.record_state_discard(reason)
            logger.info("State discarded: session=%r reason=%s", session_id, reason)
            state = None

        # Streaming: one call per completed round. Resending the last observed round returns
        # its result again without model calls, so a run whose store writes failed can finish
        # them; rounds before it are never sent again.
        observed = self._observed(state)
        pending = [rnd for rnd in rounds if rnd.round >= observed]
        if not pending:
            logger.debug("Detection skipped: session=%r reason=no new round", session_id)
            return "skipped"
        if state is not None and not ended and [rnd.round for rnd in pending] == [observed]:
            # New events but no new round: its result is stored, so a re-send would only rewrite
            # it and append a copy of it to the history. A missing result is finished below, and
            # the final run of an ended session is never skipped.
            current = await read_item(client, self._settings, ce_id, session_id, STORE_KEY)
            if current.found and judged_round(current.value) == observed:
                logger.debug("Detection skipped: session=%r reason=round stored", session_id)
                return "ok"
        failed = not await self._write(
            client,
            ce_id,
            session_id,
            INPUT_KEY,
            pending[-1].model_dump(mode="json"),
            trace_id,
            start_span,
        )
        started = time.monotonic()
        response: Any = None
        for request in pending:
            logger.debug("Detector call starting: session=%r round=%d", session_id, request.round)
            try:
                response = await self._in_thread(self._detector.detect, request, state)
            except Exception as exc:
                self._metrics.record_detector_run("failure")
                logger.debug(
                    "Detector call failed: session=%r round=%d elapsed=%.1fs",
                    session_id,
                    request.round,
                    time.monotonic() - started,
                )
                # Rounds already done stay saved, so the next run continues after them.
                if response is not None:
                    self._cache.put(session_id, response.state, state_size(response.state))
                # Class name only: the message of a refusal can quote the input.
                return self._failed(session_id, "detect", type(exc).__name__)
            state = response.state
        self._metrics.record_detector_run("success")
        self._metrics.record_detector_verdict(response.result.decision.debate_verdict)
        logger.debug(
            "Detector call finished: session=%r rounds=%d elapsed=%.1fs",
            session_id,
            len(pending),
            time.monotonic() - started,
        )

        new_state = response.state
        size = state_size(new_state)
        self._cache.put(session_id, new_state, size)
        logger.debug(
            "State cached: session=%r state_bytes=%d cached=%s cache_bytes=%d cache_entries=%d",
            session_id,
            size,
            self._cache.get(session_id) is not None,
            self._cache.bytes,
            self._cache.entries,
        )
        failed |= not await self._write(
            client,
            ce_id,
            session_id,
            STATE_KEY,
            new_state.model_dump(mode="json"),
            trace_id,
            start_span,
        )
        # The history only ever affects itself: it never changes the outcome (a failed outcome
        # re-runs the detector, and each re-run would append the same result again).
        await self._update_history(client, ce_id, session_id, trace_id, start_span)
        stored = await self._write(
            client,
            ce_id,
            session_id,
            STORE_KEY,
            self._with_dispositions(response.result, session_id, events, ended, limits),
            trace_id,
            start_span,
        )
        if stored and self._signals is not None:
            # A request of the gRPC service may be waiting for exactly this item.
            self._signals.notify(session_id)
        failed |= not stored
        return "failed" if failed else "ok"

    def _with_dispositions(
        self,
        result: Any,
        session_id: str,
        events: Sequence[dict[str, Any]],
        ended: bool,
        limits: SessionLimits | None,
    ) -> dict[str, Any]:
        """The detector's result as RADAR stores it: each agent gets its ``name`` (as the fabric
        sends it in ``source_agent_id``) and the ``disposition`` ``Evaluate`` answers."""
        always = (
            limits.always_block_agents if limits else frozenset(self._settings.always_block_agents)
        )
        blocked = (
            limits.block_verdicts if limits else frozenset(DEFAULT_ENFORCEMENT["block_verdicts"])
        )
        names = agent_names(session_id, events, session_ended=ended)
        document: dict[str, Any] = result.model_dump(mode="json")
        if len(names) < len(document["agents"]):
            logger.warning(
                "Agent names missing: session=%r agents=%d names=%d",
                session_id,
                len(document["agents"]),
                len(names),
            )
        for agent in document["agents"]:
            name = names[agent["index"]] if agent["index"] < len(names) else ""
            agent["name"] = name
            deny = name in always or agent["verdict"] in blocked
            agent["disposition"] = "deny" if deny else "allow"
        return document

    async def _update_history(
        self,
        client: ScopeApi,
        ce_id: str,
        session_id: str,
        trace_id: str | None,
        start_span: StartSpan,
    ) -> None:
        """Append the stored ``output`` (about to be replaced) to the session's ``history``.

        Nothing is written when the history is off, when there is no stored ``output`` yet, or
        when either read fails (a stored history is never replaced by a partial one). Failures
        are counted and logged with the reason only, never with the stored values."""
        length = self._settings.output_history_length
        if length <= 0:
            return
        output = await read_item(client, self._settings, ce_id, session_id, STORE_KEY)
        if output.reason is None and output.found:
            history = await read_item(client, self._settings, ce_id, session_id, HISTORY_KEY)
        else:
            history = output
        if output.reason is not None or history.reason is not None:
            reason = output.reason if output.reason is not None else history.reason
            self._metrics.record_store(False, key=HISTORY_KEY)
            self._failed(session_id, "history_read", reason or "unknown")
            return
        if not output.found:
            logger.debug("History skipped: session=%r reason=no stored output", session_id)
            return
        if history.found and not isinstance(history.value, list):
            logger.info("History discarded: session=%r reason=not an array", session_id)
        entries = append_history(history.value if history.found else None, output.value, length)
        await self._write(client, ce_id, session_id, HISTORY_KEY, entries, trace_id, start_span)

    @staticmethod
    def _observed(state: Any) -> int:
        """The last round a held state has seen; 1 when there is none (round 1 is next)."""
        if state is None:
            return 1
        document = state.model_dump(mode="json") if hasattr(state, "model_dump") else state
        observed = document.get("observed") if isinstance(document, Mapping) else None
        return observed if isinstance(observed, int) else 1

    def _discard_reason(self, state: Any) -> str | None:
        """Why a held state cannot be continued, or None when it can (or there is none).

        ``protocol``: not a state document, or not the envelope of the installed detector.
        ``config``: saved under a detector configuration other than the running one (the
        state embeds it, so changing a verdict setting ends saved sessions)."""
        if state is None:
            return None
        document = state.model_dump(mode="json") if hasattr(state, "model_dump") else state
        if (
            not isinstance(document, Mapping)
            or document.get("schema_version") != STATE_SCHEMA_VERSION
        ):
            return "protocol"
        if document.get("config") != self._detector.config.model_dump(mode="json"):
            return "config"
        return None

    async def drain(self, seconds: float) -> None:
        """Wait up to ``seconds`` for a detector call in flight; never raises."""
        future = self._running
        if future is not None and not future.done():
            logger.debug("Waiting up to %gs for the detector call in flight", seconds)
            _, pending = await asyncio.wait([future], timeout=seconds)
            if pending:
                logger.debug("Detector call abandoned: still running after %gs", seconds)

    async def _in_thread(self, fn: Callable[..., T], *args: Any) -> T:
        """Run ``fn`` in a daemon thread. Unlike ``asyncio.to_thread`` an abandoned call (the
        service is stopping) does not hold the process open: a thread cannot be cancelled."""
        loop = asyncio.get_running_loop()
        future: asyncio.Future[T] = loop.create_future()

        def settle(result: T | None, error: BaseException | None) -> None:
            if future.done():
                return
            if error is not None:
                future.set_exception(error)
            else:
                future.set_result(result)  # type: ignore[arg-type]

        def work() -> None:
            try:
                result, error = fn(*args), None
            except BaseException as exc:
                result, error = None, exc
            try:
                loop.call_soon_threadsafe(settle, result, error)
            except RuntimeError:  # the loop is closed: nobody is waiting any more
                pass

        self._running = future
        threading.Thread(target=work, daemon=True, name="detector").start()
        try:
            return await future
        finally:
            self._running = None

    async def _write(
        self,
        client: ScopeApi,
        ce_id: str,
        session_id: str,
        kind: str,
        value: Any,
        trace_id: str | None,
        start_span: StartSpan,
    ) -> bool:
        """Write one item of ``kind``. Metrics and the log name the kind, never the session as a
        label; the log line keeps its ``key=`` field, which holds the kind."""
        reason = await write_item(
            client,
            self._settings,
            build_item(
                ce_id, session_id, kind, value, trace_id, start_span.mas_id, start_span.span_id
            ),
        )
        self._metrics.record_store(reason is None, key=kind)
        logger.debug("Store write: session=%r key=%s ok=%s", session_id, kind, reason is None)
        if reason is None:
            return True
        self._failed(session_id, f"store_{kind}", reason)
        return False

    async def _ensure_application_config(
        self, client: ScopeApi, ce_id: str, start_span: StartSpan
    ) -> None:
        """Create the application's configuration item on first sight. Never fails the run."""
        if self._app_config is None or not start_span.mas_id:
            return
        try:
            await self._app_config.ensure(client, ce_id, start_span.mas_id)
        except Exception as exc:
            logger.warning("Application configuration skipped: %s", type(exc).__name__)

    def _failed(self, session_id: str, stage: str, reason: str) -> Outcome:
        self._metrics.record_detection_failure(stage)
        # %r escapes control characters in client-supplied ids.
        logger.warning("Detection failed: session=%r stage=%s reason=%s", session_id, stage, reason)
        return "failed"
