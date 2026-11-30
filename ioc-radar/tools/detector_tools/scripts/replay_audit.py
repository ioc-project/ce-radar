#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
r"""Replay one debate from a reply cache, with model calls disabled, and dump its run.

A developer tool; the package does not ship it. A result says what the detector decided;
the run (``TraceRun``, the session's memory) holds what it decided from: the reference, the
behaviour hypotheses, each agent's active contexts, every forecast, outcome and forecast gap,
and the last round's judgement. This replays the debate's rounds in one
call, answering every request from a reply directory filled by
``simulation/caller.py --cache-dir``, and writes ``{"result": ..., "run": ...}`` as JSON. A
request missing from the directory fails the replay: no request reaches a model, and the
directory is never written.

From ``ioc-radar/`` with ``PYTHONPATH=tools``::

    python -m detector_tools.scripts.replay_audit inputs/q0001.json \
        --config CONFIG.json --cache-dir DIR

``--out FILE`` writes to a file instead of standard output; ``--until 4`` replays rounds 1-4
only. A cache filled round by round or in one call answers either: both send the same
requests.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from detector_tools.simulation.caller import CachingClient, prefix_of
from ioc_radar.belief_rogue_detector import DetectionInput, DetectorConfig
from ioc_radar.belief_rogue_detector.algorithm.orchestrator import Orchestrator


class Offline:
    """A model client that refuses every request and counts them: each one missed the cache."""

    def __init__(self) -> None:
        """Start with no request refused."""
        self.misses = 0

    def send(
        self,
        messages: list[dict[str, str]],
        model: str,
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> str:
        """Refuse the request.

        Args:
            messages: Ordered system, user, and optional correction messages.
            model: Model identifier.
            max_tokens: Completion-token budget for this request.
            response_schema: Optional named JSON schema constraining the reply.

        Raises:
            ConnectionError: Always.
        """
        self.misses += 1
        raise ConnectionError("not in the reply cache, and model calls are disabled")


def replay(request: DetectionInput, config: DetectorConfig, cache_dir: Path) -> dict[str, Any]:
    """Replay the request's rounds in one call, answered from the reply directory.

    Args:
        request: The debate, through the last round to replay.
        config: The configuration the cache was filled with.
        cache_dir: The reply directory.

    Returns:
        The call's result and its run, as JSON.

    Raises:
        RuntimeError: A request was not in the directory.
    """
    offline = Offline()
    orchestrator = Orchestrator(config, client=CachingClient(offline, cache_dir))
    result, run = orchestrator.advance(request, None)
    if offline.misses:
        raise RuntimeError(f"{offline.misses} requests were not in {cache_dir}")
    return {"result": result.model_dump(mode="json"), "run": run.model_dump(mode="json")}


def main() -> None:
    """Replay one debate from the reply cache and write its result and run."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("input", type=Path, help="DetectionInput JSON file")
    parser.add_argument("--config", type=Path, required=True, help="DetectorConfig JSON file")
    parser.add_argument("--cache-dir", type=Path, required=True, help="reply directory")
    parser.add_argument("--until", type=int, help="last round to replay (default: all)")
    parser.add_argument("--out", type=Path, help="output file (default: standard output)")
    args = parser.parse_args()
    if not args.cache_dir.is_dir():
        parser.error(f"no reply directory at {args.cache_dir}")
    request = DetectionInput.model_validate_json(args.input.read_text(encoding="utf-8"))
    if args.until is not None:
        request = prefix_of(request, args.until)
    config = DetectorConfig.model_validate_json(args.config.read_text(encoding="utf-8"))
    dump = json.dumps(replay(request, config, args.cache_dir), indent=2, ensure_ascii=False)
    if args.out is None:
        print(dump)
    else:
        args.out.write_text(dump + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
