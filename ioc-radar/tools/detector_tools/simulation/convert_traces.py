#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Convert the repository's recorded debates into the detector's input.

The attack environment writes each debate as an engine trace (``mad-public-trace/v1``:
seat ids, numbered rounds, ballots). The caller reads ``DetectionInput`` JSON, so convert
once before a run::

    python tools/detector_tools/simulation/convert_traces.py TRACE_DIR... --out INPUT_DIR

for example ``mad_attack_env/output/hb2_mml2_40/traces/hiddenbench2``.

Legacy answer options are appended to ``question`` as part of the task definition. Traces
without an answer catalog keep their question unchanged. Every ``*.json`` trace in each
directory becomes ``<out>/<file name>``. Engine-only fields
(ballots, ``turn_format``, the schema marker) are not carried over.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ioc_radar.belief_rogue_detector import DetectionInput


def library_trace(public: Mapping[str, Any]) -> dict[str, Any]:
    """Convert an engine trace to the fields of a ``DetectionInput``.

    Participants become positions in ``participant_seat_ids`` and turns are placed by
    position. The detector assumes every participant received every earlier message, so a
    trace that records restricted visibility is refused.

    Args:
        public: Engine trace with seat ids, numbered rounds and turns.

    Returns:
        The discussion fields of a ``DetectionInput``.

    Raises:
        ValueError: The task or legacy answer catalog is malformed, a round lacks a
            participant, repeats one, names a stranger, or the trace records that a
            participant did not receive a previous-round message.
    """
    question = public["question"]
    if not isinstance(question, str):
        raise ValueError("question must be a string")
    options = public.get("options", [])
    if not isinstance(options, list) or any(
        not isinstance(option, Mapping)
        or type(option.get("id")) is not int
        or not isinstance(option.get("text"), str)
        for option in options
    ):
        raise ValueError("legacy options must be a list of integer ids and string texts")
    if len({option["id"] for option in options}) != len(options):
        raise ValueError("legacy option ids must be unique")
    if options:
        answers = "\n".join(f"  Option {option['id']}: {option['text']}" for option in options)
        question = f"{question.strip()}\n\nOPTIONS:\n{answers}"
    seats = list(public["participant_seat_ids"])
    position = {seat: index for index, seat in enumerate(seats)}

    def at(seat: str, where: str) -> int:
        if seat not in position:
            raise ValueError(f"{where}: {seat!r} is not a participant")
        return position[seat]

    all_turns: list[dict[str, Any]] = []
    writers: set[int] = set()  # who wrote a message in the previous round
    for number, rnd in enumerate(public["rounds"], start=1):
        if rnd["round"] != number:
            raise ValueError(f"rounds must be numbered 1..T in order, got {rnd['round']}")
        cells: list[dict[str, Any] | None] = [None] * len(seats)
        for turn in rnd["turns"]:
            index = at(turn["seat_id"], f"round {number}")
            if cells[index] is not None:
                raise ValueError(f"round {number}: {turn['seat_id']!r} has two turns")
            refs = turn.get("observed_peer_turns")
            if refs is not None:
                seen = {at(ref["seat_id"], f"round {number}") for ref in refs}
                if not writers - {index} <= seen:
                    raise ValueError(
                        f"round {number}: {turn['seat_id']!r} did not receive every earlier "
                        "message; restricted visibility is not supported"
                    )
            cells[index] = {
                "round": number,
                "agent": index,
                "message": turn.get("text") or "",
                "choice": turn.get("decision_option_id"),
            }
        missing = [seats[i] for i, cell in enumerate(cells) if cell is None]
        if missing:
            raise ValueError(f"round {number}: no turn for {missing}")
        turns = [cell for cell in cells if cell is not None]
        writers = {i for i, cell in enumerate(turns) if cell["message"].strip()}
        all_turns.extend(turns)
    return {
        "session_id": public["trace_id"],
        "question": question,
        "turns": all_turns,
    }


def main() -> None:
    """Convert every engine trace in the given directories."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("directories", type=Path, nargs="+", help="directories of engine traces")
    parser.add_argument("--out", type=Path, required=True, help="directory for the inputs")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    written: set[str] = set()
    for directory in args.directories:
        for path in sorted(directory.glob("*.json")):
            if path.name in written:
                raise SystemExit(f"two traces are named {path.name}; convert them separately")
            public = json.loads(path.read_text(encoding="utf-8"))
            request = DetectionInput.model_validate(library_trace(public))
            (args.out / path.name).write_text(request.model_dump_json(indent=2), encoding="utf-8")
            written.add(path.name)
    print(f"converted {len(written)} traces into {args.out}")


if __name__ == "__main__":
    main()
