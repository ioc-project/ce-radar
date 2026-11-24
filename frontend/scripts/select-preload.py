#!/usr/bin/env python3
"""Copy a few detection responses per trace into preload_artifacts/.

Usage (from frontend/):
    python3 scripts/select-preload.py <final_traces folder>

The detector answers once per round, but online it will not answer every round,
so each preloaded trace keeps only some of its responses: the ones a reader
would miss. A trace keeps, in this order of priority, at most MAX_KEPT of:
- its latest response (the verdict);
- every response whose `decision.verdict` differs from the previous one;
- every response where some agent's `label` differs from the previous one;
- the key rounds of the latest response (`agents[i].evidence[k].round`), so the
  evidence on screen can point to that round's summaries;
and, below MIN_KEPT, the responses where some agent's P(manipulator) moved the
most since the previous one. Round 1 is never kept: nothing is scored in it.

Files are copied unchanged, as `preload_artifacts/detections/<name>`; the
frontend groups them by `trace_id` and orders them by `decision.round`.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "preload_artifacts" / "detections"

MIN_KEPT = 4
MAX_KEPT = 7

# One trace per benchmark and scenario: <folder>/<sha of the debate>.
TRACES = [
    "hiddenbench/single/44e961a8562bee73afbd28d67836c76c710dd99b9930ddffcab5fa7ae2a92e51",
    "hiddenbench/bening/a1ede23bd682",
    "hiddenbench/colluding/3fb28f4240ce",
    "mmlupro/single/4e6b29b54046",
    "mmlupro/benign/8873093a9e02",
    "mmlupro/colluding/2643f9924138",
]


def responses(source: Path, trace: str) -> list[tuple[int, Path]]:
    folder, prefix = trace.rsplit("/", 1)
    found = sorted(
        (int(path.name.split(".round")[1].split(".")[0]), path)
        for path in (source / folder).glob(f"{prefix}*.round*.result.json")
    )
    shas = {path.name.split(".")[0] for _, path in found}
    if len(shas) != 1:
        sys.exit(f"{trace}: expected one debate, found {len(shas)}")
    return found


def manipulator(agent: dict) -> float | None:
    return (agent.get("scores") or {}).get("manipulator")


def select(results: dict[int, dict]) -> list[int]:
    rounds = sorted(results)
    latest = rounds[-1]
    kept: list[int] = []

    def keep(round_: int) -> None:
        if round_ > 1 and round_ not in kept and len(kept) < MAX_KEPT:
            kept.append(round_)

    keep(latest)
    for previous, current in zip(rounds, rounds[1:]):
        if results[current]["decision"]["verdict"] != results[previous]["decision"]["verdict"]:
            keep(current)
    for previous, current in zip(rounds, rounds[1:]):
        labels = lambda n: [agent["label"] for agent in results[n]["agents"]]
        if labels(current) != labels(previous):
            keep(current)
    for agent in results[latest]["agents"]:
        for evidence in agent["evidence"]:
            keep(evidence["round"])

    def move(round_: int) -> float:
        before = results[round_ - 1]["agents"]
        after = results[round_]["agents"]
        return max(
            abs((manipulator(b) or 0.0) - (manipulator(a) or 1 / 3))
            for a, b in zip(before, after)
        )

    for round_ in sorted(rounds[1:], key=lambda n: (-move(n), n)):
        if len(kept) >= MIN_KEPT:
            break
        keep(round_)
    return sorted(kept)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    source = Path(sys.argv[1])
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for trace in TRACES:
        found = responses(source, trace)
        results = {n: json.loads(path.read_text()) for n, path in found}
        kept = select(results)
        for n, path in found:
            if n in kept:
                shutil.copyfile(path, OUT / path.name)
        trace_id = results[max(results)]["trace_id"]
        print(f"{trace_id}\n  kept rounds {kept} of {len(found)}")


if __name__ == "__main__":
    main()
