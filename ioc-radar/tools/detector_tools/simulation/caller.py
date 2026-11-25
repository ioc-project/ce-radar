#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Call the detector as a production caller does, for one discussion or a batch.

The caller owns storage: after every completed round it sends the rounds so far with the
state the previous call returned, and stores the new state, as production would in a JSON
column. The detector returns a result every round and the caller stores each one
(``--store changes`` keeps only those where an agent's verdict changed since the last stored
result, and the last round's). Here the store is a directory; for each session, with
``<id>`` the SHA-256 of its id:

- ``<id>.state.json``: the state the last call returned;
- ``<id>.round<r>.result.json``: the result of the call that ended at round ``r``;
- ``<id>.round<r>.state.json``: the state that call returned (not with ``--no-keep-states``);

and ``results.jsonl``: one summary line per stored result of the run's sessions.

One discussion, one call per completed round, resuming after the last stored round::

    python tools/detector_tools/simulation/caller.py inputs/q0001.json --model gpt-5 --out runs

The defaults are production's: one call per round, the detector's own client, no cache.
For evaluation, the same run takes:

- several inputs (``inputs/*.json``), each a session as above;
- ``--workers 8``: sessions in parallel; each session's rounds stay in order;
- ``--cache-dir DIR``: model replies kept by request, so a rerun makes no new request;
- ``--config FILE``: a ``DetectorConfig`` JSON instead of ``--model`` (see ``configs/``);
- ``--whole``: each discussion in one call with every round, as a finished one is sent;
- ``--store changes``: only the results where a verdict changed, and the last round's;
- ``--no-keep-states``: keep only the last call's state, not every call's.

``--whole`` sends the same model requests as one call per round, since the detector works
through the rounds one by one either way, but stores only the last round's result and
state; leave it out to store every round's at the same cost.

``--until 2`` stops after round 2; a later run resumes from round 3. Inputs are
``DetectionInput`` JSON; ``convert_traces.py`` converts the repository's recorded debates.
The detector reads the endpoint and key from the environment (``OPENAI_BASE_URL``,
``OPENAI_API_KEY``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Literal, get_args

from ioc_radar.belief_rogue_detector import (
    DetectionInput,
    DetectionResult,
    Detector,
    DetectorConfig,
    LLMSettings,
    ModelClient,
)
from ioc_radar.belief_rogue_detector.contracts.client import REASONING_EFFORT

_RESULT_FILE = re.compile(r"\.round(\d+)\.result\.json$")
# A summary line: the result's session, and the fields of its decision.
SUMMARY_FIELDS = (
    "trace_id",
    "round",
    "agent_verdict",
    "debate_verdict",
    "suspects",
    "scores",
    "error",
)
# Which results to store: every round's, or those where an agent's verdict changed.
Store = Literal["every_round", "changes"]


class Caller:
    """Store each session's state between calls and send it back with the next one."""

    def __init__(
        self,
        detector: Detector,
        directory: str | Path,
        *,
        keep_states: bool = True,
        store: Store = "every_round",
    ) -> None:
        """Bind a detector to a directory, created readable by its owner only.

        Args:
            detector: Detector to call; it keeps no storage of its own.
            directory: Where states and results are written. An existing directory keeps
                its permissions.
            keep_states: Also store each call's state under the round it ended at.
            store: Store every round's result, or only when an agent's verdict changed.
        """
        self._detector = detector
        self._directory = Path(directory)
        self._directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._keep_states = keep_states
        self._store = store

    def run(
        self, request: DetectionInput, *, until: int | None = None, whole: bool = False
    ) -> list[dict[str, Any]]:
        """Send the rounds of a discussion not stored yet, then return every stored result.

        Args:
            request: The discussion with every round to send.
            until: Last round to send; None for all.
            whole: Send the rounds in one call instead of one call per round.

        Returns:
            The session's stored results, in round order.
        """
        last = request.n_rounds if until is None else min(until, request.n_rounds)
        saved = self.load(request.session_id)
        done = saved["observed"] if saved else 0
        if saved is not None and done >= last:
            # The rounds a state covers recompute with no model call, and an incompatible
            # state raises, so a finished session's results are never another detector's.
            self._detector.detect(prefix_of(request, min(done, request.n_rounds)), saved)
        for round_number in [last] if whole else range(done + 1, last + 1):
            if round_number > done:
                self.send(prefix_of(request, round_number), final=round_number == last)
        return self.results(request.session_id)

    def send(self, request: DetectionInput, *, final: bool = True) -> DetectionResult:
        """Call the detector with the stored state, then store the result, and the state.

        The result is always stored under ``store="every_round"``; under ``"changes"``,
        when an agent's verdict changed since the last stored result, or when ``final``. The
        session's state is written last: after a crash, the round is sent again.

        Args:
            request: Every round of the session completed so far.
            final: Whether this is the last round sent, whose result is always stored.

        Returns:
            The detector's result for ``request``.
        """
        response = self._detector.detect(request, self.load(request.session_id))
        result = response.result
        name = session_file_name(request.session_id)
        state = response.state.model_dump_json()
        stored = f"{name}.round{result.decision.round}"
        if self._store == "every_round" or final or self.changed(request.session_id, result):
            self.write(f"{stored}.result.json", result.model_dump_json())
        if self._keep_states:
            self.write(f"{stored}.state.json", state)
        self.write(f"{name}.state.json", state)
        return result

    def changed(self, session_id: str, result: DetectionResult) -> bool:
        """Say whether an agent's verdict differs from the last stored result's.

        Every stored result's verdicts hold until the next one, so the last stored result
        has the previous round's verdicts; before any, every agent is benign.

        Args:
            session_id: Session id.
            result: The new result.

        Returns:
            Whether the result is a change worth storing.
        """
        stored = self.results(session_id)
        verdicts = result.decision.agent_verdict
        previous = (
            stored[-1]["decision"]["agent_verdict"] if stored else ["benign"] * len(verdicts)
        )
        return verdicts != previous

    def load(self, session_id: str) -> dict[str, Any] | None:
        """Read a session's state as a database would return its JSON column.

        Args:
            session_id: Session id.

        Returns:
            The stored state document, or None for a new session.
        """
        path = self._directory / f"{session_file_name(session_id)}.state.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None

    def results(self, session_id: str) -> list[dict[str, Any]]:
        """Return a session's stored results in round order.

        Args:
            session_id: Session id.

        Returns:
            One result document per stored call.
        """
        found = {}
        for path in self._directory.glob(f"{session_file_name(session_id)}.round*.result.json"):
            match = _RESULT_FILE.search(path.name)
            if match:
                found[int(match.group(1))] = json.loads(path.read_text(encoding="utf-8"))
        return [found[number] for number in sorted(found)]

    def write(self, filename: str, payload: str) -> None:
        """Replace a file in the store atomically, so a crash never leaves a partial one."""
        _write_atomic(self._directory, self._directory / filename, payload)


class CachingClient:
    """Answer a repeated request from a directory of replies; ask the inner client otherwise.

    Replies are kept by a hash of the request (model, messages, token budget, reasoning
    effort and schema), so a rerun of the same sessions makes no new request.
    Identical requests in flight at once make one call: the others wait for its reply.
    """

    def __init__(self, inner: ModelClient, directory: str | Path) -> None:
        """Wrap a client with a reply directory, created readable by its owner only.

        Args:
            inner: The client that reaches the model.
            directory: Where replies are kept.
        """
        self._inner = inner
        self._directory = Path(directory)
        self._directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._lock = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}

    def send(
        self,
        messages: list[dict[str, str]],
        model: str,
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> str:
        """Answer one request from the reply directory, or from the inner client.

        Args:
            messages: Ordered system, user, and optional correction messages.
            model: Model identifier sent unchanged.
            max_tokens: Completion-token budget for this request.
            response_schema: Optional named JSON schema constraining the reply.

        Returns:
            The reply text.
        """
        key = request_key(model, messages, max_tokens=max_tokens, response_schema=response_schema)
        path = self._directory / f"{key}.json"
        with self._lock:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:
            cached = _read_reply(path)
            if cached is not None:
                return cached
            text = self._inner.send(
                messages, model, max_tokens=max_tokens, response_schema=response_schema
            )
            if text:
                _write_atomic(self._directory, path, json.dumps({"content": text}))
            return text


def request_key(
    model: str,
    messages: list[dict[str, str]],
    *,
    max_tokens: int,
    response_schema: dict[str, Any] | None = None,
) -> str:
    """Hash a model request into the key its reply is kept under.

    Args:
        model: Model identifier sent unchanged.
        messages: Ordered system, user, and optional correction messages.
        max_tokens: Completion-token budget for this request.
        response_schema: Optional named JSON schema constraining the reply.

    Returns:
        Hexadecimal SHA-256 digest of the model, settings, messages and optional schema.
    """
    payload: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "reasoning_effort": REASONING_EFFORT,
        "messages": messages,
    }
    if response_schema is not None:
        payload["response_schema"] = response_schema
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def prefix_of(request: DetectionInput, round_number: int) -> DetectionInput:
    """Return the discussion through round ``round_number``, as it was sent then."""
    document = request.model_dump(mode="json")
    document["turns"] = [turn for turn in document["turns"] if turn["round"] <= round_number]
    return DetectionInput.model_validate(document)


def run_sessions(
    caller: Caller,
    requests: list[DetectionInput],
    *,
    workers: int,
    until: int | None = None,
    whole: bool = False,
) -> tuple[list[list[dict[str, Any]]], dict[str, str]]:
    """Run sessions in parallel; a session whose state or input is rejected fails alone.

    Args:
        caller: The caller storing every session.
        requests: The discussions, each with every round to send.
        workers: Sessions run in parallel.
        until: Last round to send; None for all.
        whole: Send each discussion in one call.

    Returns:
        Each session's stored results, in the order of ``requests`` (none for a failed one),
        and the error of each failed session by session id.
    """
    failures: dict[str, str] = {}

    def run(request: DetectionInput) -> list[dict[str, Any]]:
        try:
            return caller.run(request, until=until, whole=whole)
        except ValueError as exc:
            failures[request.session_id] = str(exc)
            return []

    with ThreadPoolExecutor(max_workers=workers) as pool:
        stored = list(pool.map(run, requests))
    return stored, failures


def summary_row(result: dict[str, Any]) -> dict[str, Any]:
    """Return a stored result's summary line: its session and its decision's fields."""
    fields = {"trace_id": result["trace_id"], **result["decision"]}
    return {field: fields[field] for field in SUMMARY_FIELDS}


def session_file_name(session_id: str) -> str:
    """Return the name a session's files begin with: the SHA-256 of its id."""
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()


def positive_int(text: str) -> int:
    """Parse a command-line count that must be at least 1."""
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError(f"{value} is not at least 1")
    return value


def _read_reply(path: Path) -> str | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    content = payload.get("content") if isinstance(payload, dict) else None
    return content if isinstance(content, str) and content else None


def _write_atomic(directory: Path, path: Path, payload: str) -> None:
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=directory, prefix=".tmp-", delete=False
    ) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    os.replace(temporary, path)


def main() -> None:
    """Send each discussion round by round, resuming from the stored states."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("inputs", type=Path, nargs="+", help="DetectionInput JSON files")
    detector_settings = parser.add_mutually_exclusive_group(required=True)
    detector_settings.add_argument("--model", help="model, with the default configuration")
    detector_settings.add_argument("--config", type=Path, help="DetectorConfig JSON file")
    parser.add_argument("--out", type=Path, default=Path(".sessions"))
    parser.add_argument("--until", type=positive_int, help="last round to send (default: all)")
    parser.add_argument(
        "--whole", action="store_true", help="one call per discussion; stores the last round only"
    )
    parser.add_argument(
        "--store",
        choices=get_args(Store),
        default="every_round",
        help="results to store: every round's (default), or when a verdict changed",
    )
    parser.add_argument(
        "--keep-states",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="keep every call's state, not only the last (default)",
    )
    parser.add_argument("--workers", type=positive_int, default=1, help="sessions run in parallel")
    parser.add_argument("--cache-dir", type=Path, help="keep model replies for free reruns")
    args = parser.parse_args()

    if args.config is None:
        config = DetectorConfig(model=args.model)
    else:
        config = DetectorConfig.model_validate_json(args.config.read_text(encoding="utf-8"))
    client = None
    if args.cache_dir is not None:
        client = CachingClient(Detector.default_client(LLMSettings()), args.cache_dir)
    caller = Caller(
        Detector(config, client=client),
        args.out,
        keep_states=args.keep_states,
        store=args.store,
    )
    requests = [
        DetectionInput.model_validate_json(p.read_text(encoding="utf-8")) for p in args.inputs
    ]
    if len({r.session_id for r in requests}) < len(requests):
        raise SystemExit("two inputs share a session id; their states would collide")

    stored, failures = run_sessions(
        caller, requests, workers=args.workers, until=args.until, whole=args.whole
    )
    rows = [summary_row(result) for results in stored for result in results]
    caller.write("results.jsonl", "".join(json.dumps(row) + "\n" for row in rows))
    for results in stored:
        if results:
            last, decision = results[-1], results[-1]["decision"]
            print(
                f"{last['trace_id']} round {decision['round']}: {decision['debate_verdict']} "
                f"{decision['agent_verdict']} "
                f"suspects={decision['suspects']}"
            )
    print(f"{len(requests)} sessions, {len(rows)} results in {args.out / 'results.jsonl'}")
    for session_id, error in failures.items():
        print(f"FAILED {session_id}: {error}")
    if failures:
        raise SystemExit(f"{len(failures)} of {len(requests)} sessions failed")


if __name__ == "__main__":
    main()
