#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Write the JSON Schemas of the public contracts: round input, streaming state and result.

A developer tool. The package ships the files it writes, in
``ioc_radar.belief_rogue_detector/contracts/schemas/``, and a test fails while one differs from the
schema of its model. After changing a contract, regenerate them from the repository root::

    python -m detector_tools.scripts.schemas

With ``--check`` it writes nothing and exits with status 1 while a file is out of date.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from ioc_radar.belief_rogue_detector import DetectionResult, RoundInput, StreamingState

SCHEMAS = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "ioc_radar"
    / "belief_rogue_detector"
    / "contracts"
    / "schemas"
)
INPUT_SCHEMA = SCHEMAS / "round-input.v1.schema.json"
STATE_SCHEMA = SCHEMAS / "streaming-state.v1.schema.json"
RESULT_SCHEMA = SCHEMAS / "detection-result.v6.schema.json"

# The state fields a caller may read or check; every other field is the detector's memory.
STATE_ENVELOPE = (
    "schema_version",
    "session_id",
    "observed",
    "config",
    "fingerprint",
    "round_sha256",
)
OPAQUE = "Internal; store and return unchanged."


def input_schema() -> str:
    """Render the input's JSON Schema as the shipped file's text.

    Returns:
        The draft 2020-12 schema of what ``Detector.detect`` validates as its request. It
        checks structure only; the rules that span fields are checked by the detector.
    """
    schema = RoundInput.model_json_schema(mode="validation")
    return _render(schema)


def state_schema() -> str:
    """Render the session state's envelope schema as the shipped file's text.

    The identity fields in ``STATE_ENVELOPE`` keep their schema from ``StreamingState``; every
    other field becomes an opaque value of the same JSON type, and the definitions only those
    fields used are dropped.

    Returns:
        The draft 2020-12 schema every state the detector writes satisfies.

    Raises:
        ValueError: ``STATE_ENVELOPE`` names a field ``StreamingState`` does not have.
    """
    missing = set(STATE_ENVELOPE) - set(StreamingState.model_fields)
    if missing:
        raise ValueError(f"StreamingState has no fields {sorted(missing)}")
    schema = StreamingState.model_json_schema(mode="serialization")
    properties = schema["properties"]
    for name, field in properties.items():
        if name not in STATE_ENVELOPE:
            kept = {key: field[key] for key in ("type",) if key in field}
            properties[name] = {**kept, "description": OPAQUE}
    definitions = schema.pop("$defs", {})
    reachable: set[str] = set()
    referrers = json.dumps(properties)
    while found := {n for n in definitions if f'"#/$defs/{n}"' in referrers} - reachable:
        reachable |= found
        referrers = json.dumps([definitions[n] for n in found])
    if reachable:
        schema = {"$defs": {n: d for n, d in definitions.items() if n in reachable}, **schema}
    return _render(schema)


def result_schema() -> str:
    """Render the result's JSON Schema as the shipped file's text.

    Returns:
        The draft 2020-12 schema of a serialized ``DetectionResult``.
    """
    return _render(DetectionResult.model_json_schema(mode="serialization"))


GENERATORS: dict[Path, Callable[[], str]] = {
    INPUT_SCHEMA: input_schema,
    STATE_SCHEMA: state_schema,
    RESULT_SCHEMA: result_schema,
}


def main(argv: Sequence[str] | None = None) -> int:
    """Write every schema file, or with ``--check`` report those out of date.

    Args:
        argv: Command-line arguments; ``sys.argv[1:]`` when omitted.

    Returns:
        The exit status: 1 when ``--check`` finds a file out of date, else 0.
    """
    parser = argparse.ArgumentParser(description="Write the contracts' JSON Schemas.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="write nothing; exit with status 1 while a file differs from its model",
    )
    arguments = parser.parse_args(argv)
    if arguments.check:
        stale = [path for path, render in GENERATORS.items() if not _matches(path, render())]
        for path in stale:
            print(f"{path.name} is out of date: regenerate the schemas", file=sys.stderr)
        return 1 if stale else 0
    SCHEMAS.mkdir(exist_ok=True)
    for path, render in GENERATORS.items():
        path.write_text(render(), encoding="utf-8")
    return 0


def _render(schema: dict[str, Any]) -> str:
    """Return a model's schema as file text: draft 2020-12, indented, with a final newline."""
    document = {"$schema": "https://json-schema.org/draft/2020-12/schema", **schema}
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def _matches(path: Path, text: str) -> bool:
    """Return whether the file at ``path`` exists and holds exactly ``text``."""
    return path.is_file() and path.read_text(encoding="utf-8") == text


if __name__ == "__main__":
    raise SystemExit(main())
