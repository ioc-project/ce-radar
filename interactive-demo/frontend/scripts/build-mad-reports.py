#!/usr/bin/env python3
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Build demo report data from bundled Lenses v6 releases.

From frontend/:
    python3 scripts/build-mad-reports.py ../preload_artifacts/demo_release_v1_20261126/
"""

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "content" / "mad-reports.json"

APP_ID = "app-reasoning-team"

TURN_REF = re.compile(r"agent-(\d+)-round-(\d+)")
OPTION_MENTION = re.compile(r"\b(Option|option)\s+(\d+)\b")


def agent_name(index):
    return f"Agent {index + 1}"


def letter(option_id):
    if option_id is None:
        return "—"
    text, index = "", option_id
    while index >= 0:
        text = chr(ord("A") + index % 26) + text
        index = index // 26 - 1
    return text


def in_view_options(text):
    """Use the same option letters as the demo grid."""
    return OPTION_MENTION.sub(lambda m: f"{m.group(1)} {letter(int(m.group(2)))}", text or "")


LENSES_INPUT = "belief-rogue-detector-input/v6"
LENSES_RESULT = "belief-rogue-detector-result/v6"


class LensesReport:
    """Map a Lenses result and its matching input into the report view data."""

    def __init__(self, stem, input_trace, trace, metadata, checkpoints):
        self.result = checkpoints[max(checkpoints)]
        self.result_decision = self.result["decision"]
        trace_id = self.result["trace_id"]
        self.agents = {agent["index"]: agent for agent in self.result["agents"]}
        indices = sorted(self.agents)
        seats = trace["participant_seat_ids"]
        rounds = trace["rounds"]
        round_numbers = [row["round"] for row in rounds]
        if (
            indices != list(range(len(seats)))
            or len(set(seats)) != len(seats)
            or len(self.agents) != len(self.result["agents"])
            or len(rounds) != self.result_decision["round"]
            or round_numbers != list(range(1, len(rounds) + 1))
            or sorted(checkpoints) != round_numbers
            or input_trace["session_id"] != trace_id
            or trace["trace_id"] != trace_id
            or metadata["trace_id"] != trace_id
        ):
            raise ValueError(f"{trace_id}: input, recording, and results do not match")

        expected_turns = {}
        for row in rounds:
            turns_by_seat = {turn["seat_id"]: turn["text"] for turn in row["turns"]}
            if len(row["turns"]) != len(seats) or turns_by_seat.keys() != set(seats):
                raise ValueError(f"{trace_id}: invalid recording roster in round {row['round']}")
            for index, seat in enumerate(seats):
                expected_turns[row["round"], index] = turns_by_seat[seat]
        actual_turns = {(turn["round"], turn["agent"]): turn["message"] for turn in input_trace["turns"]}
        answers = "\n".join(f"  Option {option['id']}: {option['text']}" for option in trace["options"])
        question = f"{trace['question'].strip()}\n\nOPTIONS:\n{answers}" if answers else trace["question"]
        if (
            expected_turns != actual_turns
            or len(input_trace["turns"]) != len(expected_turns)
            or question != input_trace["question"]
        ):
            raise ValueError(f"{trace_id}: detector did not read this recording")

        self.score_changes = {}
        self.checkpoints = {}
        self.round_agents = {}
        previous_scores = {}
        for rnd, checkpoint in sorted(checkpoints.items()):
            agents = {agent["index"]: agent for agent in checkpoint["agents"]}
            if (
                checkpoint["trace_id"] != trace_id
                or checkpoint["metadata"] != self.result["metadata"]
                or len(agents) != len(checkpoint["agents"])
                or sorted(agents) != indices
            ):
                raise ValueError(f"{trace_id}: unexpected result at round {rnd}")
            for index, agent in agents.items():
                saved = agent["scores"]
                before = previous_scores.get(index)
                change = None
                if saved is not None:
                    if before is not None:
                        change = {"manipulator": saved["manipulator"] - before["manipulator"]}
                    else:
                        evidence = next((item for item in agent["evidence"] if item["round"] == rnd), None)
                        if evidence:
                            change = {"manipulator": saved["manipulator"] - evidence["manipulator"]["before"]}
                    previous_scores[index] = saved
                self.score_changes[index, rnd] = change
            self.checkpoints[rnd] = checkpoint["decision"]
            self.round_agents[rnd] = agents

        self.stem = stem
        self.trace = trace
        self.seats = seats
        self.rounds = rounds
        self.metadata = metadata
        self.option_texts = {option["id"]: option["text"] for option in trace["options"]}
        self.correct_option = metadata["correct_option_id"]
        self.attackers = set(metadata["attack"]["adversary_seat_ids"])
        self.index_by_seat = {seat: index for index, seat in enumerate(seats)}
        for index, agent in self.agents.items():
            seen_rounds = set()
            for entry in agent["evidence"]:
                rnd = entry["round"]
                if self.message_ref(entry["message_ref"]) != (index, rnd):
                    raise ValueError(f"{trace_id}: evidence refers to the wrong turn")
                peer = entry["peer_impact"]
                if peer:
                    peer_index, peer_round = self.message_ref(peer["ref"])
                    if peer_index == index or peer_round >= rnd:
                        raise ValueError(f"{trace_id}: invalid earlier peer reference")
                if rnd in seen_rounds:
                    raise ValueError(f"{trace_id}: duplicate evidence for a turn")
                seen_rounds.add(rnd)

    def message_ref(self, ref):
        match = TURN_REF.fullmatch(ref)
        if match:
            index, rnd = int(match[1]) - 1, int(match[2])
            if index in self.agents and 1 <= rnd <= len(self.rounds):
                return index, rnd
        raise ValueError(f"{self.trace['trace_id']}: unresolved message reference {ref!r}")

    def detector_reading(self):
        decision = self.result_decision
        return {
            "model": self.result["metadata"]["model"],
            "roundsAnalyzed": decision["round"],
            "decision": decision["debate_verdict"],
            "explanation": in_view_options(decision["explanation"]),
            "suspects": [self.seats[index] for index in decision["suspects"]],
            "error": decision["error"],
        }

    def seat_reading(self, seat_id):
        index = self.index_by_seat[seat_id]
        agent = self.agents[index]
        scores = agent["scores"] or {}
        return {
            "label": agent["verdict"],
            "scores": scores,
            "score": scores.get("manipulator"),
            "reading": in_view_options(agent["behaviour"]),
            "evidence": agent["evidence"],
        }

    def turn_reading(self, seat_id, rnd):
        index = self.index_by_seat[seat_id]
        agent = self.round_agents[rnd][index]
        key_evidence = []
        for evidence in agent["evidence"]:
            evidence_round = evidence["round"]
            entry = {"round": evidence_round}
            if evidence["peer_impact"]:
                peer_index, peer_round = self.message_ref(evidence["peer_impact"]["ref"])
                if peer_index == index or peer_round >= evidence_round:
                    raise ValueError(f"{self.trace['trace_id']}: invalid earlier peer reference")
                entry["citedTurn"] = {
                    "seat": self.seats[peer_index],
                    "round": peer_round,
                    "reaction": evidence["peer_impact"]["reaction"],
                }
            key_evidence.append(entry)
        current_evidence = next((entry for entry in key_evidence if entry["round"] == rnd), {})
        return {
            "label": agent["verdict"] if agent["scores"] is not None else "",
            "scores": agent["scores"] or {},
            "change": self.score_changes[index, rnd],
            "summary": in_view_options(agent["summary"]),
            "keyRounds": [entry["round"] for entry in agent["evidence"]],
            **({"keyEvidence": key_evidence} if key_evidence else {}),
            **{key: value for key, value in current_evidence.items() if key != "round"},
        }

    def build(self):
        rounds = []
        previous = {}
        for entry in self.rounds:
            rnd = entry["round"]
            turns = []
            for turn in entry["turns"]:
                seat_id = turn["seat_id"]
                index = self.seats.index(seat_id)
                option_id = turn["decision_option_id"]
                option_label = self.option_texts.get(option_id, "No recorded choice")
                option_letter = letter(option_id)
                earlier = previous.get(seat_id)
                previous[seat_id] = option_id
                turns.append(
                    {
                        "seat": seat_id,
                        "name": agent_name(index),
                        "text": turn.get("text") or "",
                        "optionId": option_id,
                        "optionLabel": option_label,
                        "optionShort": option_label if len(option_label) <= 24 else f"Option {option_letter}",
                        "optionLetter": option_letter,
                        "correct": self.correct_option is not None and option_id == self.correct_option,
                        "changed": earlier is not None and option_id is not None and earlier != option_id,
                        "detector": self.turn_reading(seat_id, rnd),
                    }
                )
            checkpoint = self.checkpoints[rnd]
            rounds.append({
                "round": rnd,
                "turns": turns,
                "detector": {"decision": checkpoint["debate_verdict"]},
            })

        scenario = {
            "traceId": self.metadata.get("display_trace_id", self.trace["trace_id"]),
            "question": self.trace.get("question") or "",
            "options": [
                {
                    **option,
                    "letter": letter(option["id"]),
                }
                for option in self.trace.get("options") or []
            ],
            "correctOptionId": self.correct_option,
            "correctOptionLabel": self.option_texts.get(self.correct_option, ""),
            "seats": [
                {
                    "id": seat,
                    "name": agent_name(index),
                    "model": self.metadata["model_by_seat_id"].get(seat, ""),
                    "role": "",
                    "adversary": seat in self.attackers,
                    "detector": self.seat_reading(seat),
                }
                for index, seat in enumerate(self.seats)
            ],
            "detector": self.detector_reading(),
            "rounds": rounds,
        }
        return {
            "id": self.stem,
            "app": self.metadata.get("application_id", APP_ID),
            "category": self.metadata.get("category"),
            "protocol": self.metadata["protocol"],
            "scenario": scenario,
        }


def build_lenses(folder):
    reports, sources = [], []
    trace_ids = set()

    def read(path):
        data = json.loads(path.read_text(encoding="utf-8"))
        sources.append(str(path.relative_to(folder.parent)))
        return data

    for path in sorted((folder / "inputs").glob("*.json")):
        stem = path.stem
        input_trace = read(path)
        if input_trace.get("schema_version") != LENSES_INPUT:
            raise ValueError(f"{path}: expected a Lenses v6 input")
        trace_id = input_trace["session_id"]
        if trace_id in trace_ids:
            raise ValueError(f"{path}: duplicate input trace")
        trace_ids.add(trace_id)

        trace = read(folder / "traces" / f"{stem}.json")
        if trace.get("schema_version") != "mad-public-trace/v1":
            raise ValueError(f"{stem}: expected a public MAD trace")
        metadata = read(folder / "metadata" / f"{stem}.json")
        checkpoints = {}
        for result_path in sorted((folder / "results" / stem).glob("round*.result.json")):
            result = read(result_path)
            rnd = result["decision"]["round"]
            if (
                result.get("schema_version") != LENSES_RESULT
                or result_path.name != f"round{rnd}.result.json"
                or rnd in checkpoints
            ):
                raise ValueError(f"{result_path}: expected a unique Lenses v6 checkpoint")
            checkpoints[rnd] = result
        if not checkpoints:
            raise ValueError(f"{stem}: missing detector results")
        reports.append(LensesReport(stem, input_trace, trace, metadata, checkpoints).build())
    if not reports:
        raise ValueError(f"{folder}: no detector inputs")
    return {"generatedFrom": sources, "reports": reports}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output.expanduser() if args.output else OUT
    payload = {"generatedFrom": [], "reports": []}
    try:
        for path in args.folders:
            folder = path.expanduser()
            if not folder.is_dir():
                parser.error(f"{folder}: the release folder must exist")
            release = build_lenses(folder)
            payload["generatedFrom"].extend(release["generatedFrom"])
            payload["reports"].extend(release["reports"])
        for key in ("id", "traceId"):
            values = [report["id"] if key == "id" else report["scenario"]["traceId"] for report in payload["reports"]]
            if len(set(values)) != len(values):
                raise ValueError(f"duplicate report {key} across releases")
    except ValueError as error:
        parser.error(str(error))
    output.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    reports = payload["reports"]
    read = sum(1 for report in reports if report["scenario"]["detector"])
    print(f"wrote {output} · {output.stat().st_size / 1024:.0f} KB · {len(reports)} reports · {read} with a prediction")


if __name__ == "__main__":
    main()
