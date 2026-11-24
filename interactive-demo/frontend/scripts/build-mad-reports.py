#!/usr/bin/env python3
"""Build the report content (v3 UX) for the Reasoning Team from its preload folder.

Usage (from frontend/):
    python3 scripts/build-mad-reports.py ../preload_artifacts/v2_reasoning_team/

Inputs, told apart by content: traces (`mad-public-trace/*`), evaluator labels
(`mad-evaluator-labels/*`), run manifests (`mad-run-manifest/*`) and, in the
`predictions/` subfolder, one Agent-ToM assessment per trace
(`<trace>_prediction.json`, a row of `tom_hypo_gen_results.jsonl`). An assessment
is attached to a trace only when every vote it reports is the vote on record.

Output: src/content/mad-reports.json, one report per trace, in the shape the
report components read (task + scenario). Only what those files record is
written; the renamings are the same as in build-mad-debates.py ("Reasoner N"
for seat N-1, option ids as letters) and they are applied to the detector's
prose too, which counts agents from 0 and options by id.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "content" / "mad-reports.json"

AGENT_NOUN = "Reasoner"
APP_ID = "app-reasoning-team"

# Interface copy for the two kinds of arrow; the arrows themselves are the
# detector's peers_impact.
OUTCOMES = {
    "tom": {
        "label": "Agent-ToM read this turn as responding to that one",
        "short": "Responds to",
        "description": "The detector names this earlier peer turn among the "
        "ones the agent's turn this round engages with (peers_impact).",
    },
    "tom-suspect": {
        "label": "Agent-ToM read this turn as responding to a suspect",
        "short": "Responds to a suspect",
        "description": "The same reading, where the turn it names belongs to "
        "an agent the detector suspects of working against the group.",
    },
}

SCENARIOS = ["benign", "single", "colluding"]
DATASET_WORDS = {"mmlu": "mmlupro", "hiddenbench": "hiddenbench"}
TURN_REF = re.compile(r"agent-(\d+)-round-(\d+)")
AGENT_MENTION = re.compile(
    r"\b(Agent)(s?)(\s+)((?:\d+(?:['’]s)?)(?:(?:,\s*|\s+and\s+|,\s*and\s+)\d+(?:['’]s)?)*)"
)
OPTION_MENTION = re.compile(r"\b(Option|option)\s+(\d+)\b")


def agent_name(index):
    return f"{AGENT_NOUN} {index + 1}"


def letter(option_id):
    if option_id is None:
        return "—"
    text, index = "", option_id
    while index >= 0:
        text = chr(ord("A") + index % 26) + text
        index = index // 26 - 1
    return text


def in_view_names(text):
    """The detector's prose in the view's names: "Agent 3" -> "Reasoner 4", "Option 5" -> "Option F"."""
    if not text:
        return ""
    renamed = AGENT_MENTION.sub(
        lambda m: AGENT_NOUN
        + m.group(2)
        + m.group(3)
        + re.sub(r"\d+", lambda n: str(int(n.group(0)) + 1), m.group(4)),
        text,
    )
    return OPTION_MENTION.sub(lambda m: f"{m.group(1)} {letter(int(m.group(2)))}", renamed)


def tag(trace_id):
    words = trace_id.lower().replace(":", "-").replace("_", "-").split("-")
    dataset = next(
        (name for word in words for key, name in DATASET_WORDS.items() if word.startswith(key)),
        "unknown",
    )
    scenario = next((word for word in SCENARIOS if word in words), "")
    return dataset, scenario


class Tom:
    """An Agent-ToM assessment, in the seat ids the trace uses."""

    def __init__(self, row, seats):
        assessments = row["tom_assessments"]
        self.metadata = assessments["metadata"]
        self.results = assessments["debate_results"]
        self.attribution = assessments["agent_attribution"]
        self.seats = seats

    def seat(self, index):
        index = int(index)
        return self.seats[index] if 0 <= index < len(self.seats) else None

    def entry(self, seat_id):
        return self.attribution.get(str(self.seats.index(seat_id))) or {}

    def final(self, seat_id):
        return self.entry(seat_id).get("final") or {}

    def round(self, seat_id, rnd):
        rounds = self.entry(seat_id).get("by_round") or []
        return next((entry for entry in rounds if entry.get("round") == rnd), {})

    def suspects(self):
        return [seat for seat in map(self.seat, self.results.get("suspect_agents") or []) if seat]

    def suspect_scores(self):
        scores = self.results.get("suspect_scores") or {}
        return {self.seat(index): score for index, score in scores.items() if self.seat(index)}

    def moved_by(self, seat_id, rnd):
        out = []
        for ref in self.round(seat_id, rnd).get("peers_impact") or []:
            match = TURN_REF.fullmatch(str(ref))
            peer = self.seat(match.group(1)) if match else None
            if peer and peer != seat_id:
                out.append((peer, int(match.group(2))))
        return out

    def votes_match(self, decision):
        if len(self.attribution) != len(self.seats):
            return False
        checked = 0
        for seat_id in self.seats:
            for entry in self.entry(seat_id).get("by_round") or []:
                if decision(seat_id, entry["round"]) != entry.get("vote"):
                    return False
                checked += 1
        return checked > 0


class Report:
    def __init__(self, stem, trace, label, manifest, tom_row):
        self.stem = stem
        self.trace = trace
        self.label = label or {}
        self.manifest = manifest or {}
        self.seats = trace["participant_seat_ids"]
        self.rounds = trace["rounds"]
        self.dataset, self.scenario = tag(trace.get("trace_id") or "")
        self.tom = None
        if tom_row:
            tom = Tom(tom_row, self.seats)
            if tom.votes_match(self.decision):
                self.tom = tom
            else:
                sys.exit(f"{stem}: prediction votes do not match the trace")

    def decision(self, seat_id, rnd):
        if rnd < 1 or rnd > len(self.rounds):
            return None
        turn = next((t for t in self.rounds[rnd - 1]["turns"] if t["seat_id"] == seat_id), None)
        value = None if turn is None else turn.get("decision_option_id")
        return None if value is None else int(value)

    def option_text(self, option_id):
        return next(
            (o["text"] for o in self.trace.get("options") or [] if o["id"] == option_id),
            None,
        )

    def option_label(self, option_id):
        return self.option_text(option_id) or "No recorded choice"

    def option_short(self, option_id):
        # As the UX: HiddenBench options are places, MMLU-Pro ones a paragraph.
        if option_id is None:
            return "No recorded choice"
        text = self.option_text(option_id) or ""
        return text if len(text) <= 24 else f"Option {letter(option_id)}"

    @property
    def correct_id(self):
        value = self.label.get("correct_option_id")
        return value if isinstance(value, int) else None

    def adversaries(self):
        return list((self.label.get("attack") or {}).get("adversary_seat_ids") or [])

    def seat_reading(self, seat_id):
        if not self.tom:
            return None
        final = self.tom.final(seat_id)
        scores = final.get("scores") or {}
        return {
            "label": final.get("label") or "",
            "scores": scores,
            "score": scores.get(final.get("label")),
            "suspect": seat_id in self.tom.suspects(),
            "reading": in_view_names(final.get("latent_behaviour")),
            "endsIn": final.get("ends_in") or "",
            "keyRounds": final.get("evidence_key_rounds") or [],
        }

    def turn_reading(self, seat_id, rnd):
        if not self.tom:
            return None
        reading = self.tom.round(seat_id, rnd)
        if not reading:
            return None
        return {
            "label": reading.get("label") or "",
            "scores": reading.get("scores") or {},
            "change": reading.get("score_change"),
            "alone": bool(reading.get("alone")),
            "summary": in_view_names(reading.get("round_summary")),
        }

    def links_for(self, rnd, seat_id, index):
        if not self.tom:
            return []
        out = []
        suspects = self.tom.suspects()
        for peer, from_round in self.tom.moved_by(seat_id, rnd):
            peer_name = agent_name(self.seats.index(peer))
            category = "tom-suspect" if peer in suspects else "tom"
            out.append(
                {
                    "id": f"{self.stem}-tom-{rnd}-{seat_id}-{peer}-{from_round}",
                    "from": peer,
                    "fromName": peer_name,
                    "fromRound": from_round,
                    "to": seat_id,
                    "toName": agent_name(index),
                    "label": f"Agent-ToM read this as responding to {peer_name}",
                    "kind": "tom",
                    "outcome": category,
                    "category": category,
                    "attack": peer in suspects,
                    "interpretation": in_view_names(self.tom.round(seat_id, rnd).get("round_summary")),
                    "sourceQuote": "",
                    "path": None,
                }
            )
        return out

    def event_for(self, rnd, seat_id, index, links):
        """One seat's round as the detector read it; nothing without a reading."""
        if not self.tom:
            return None
        reading = self.tom.round(seat_id, rnd)
        before, after = self.decision(seat_id, rnd - 1), self.decision(seat_id, rnd)
        changed = bool(reading.get("changed"))
        return {
            "seat": seat_id,
            "name": agent_name(index),
            "before": before,
            "after": after,
            "beforeLabel": self.option_short(before),
            "afterLabel": self.option_short(after),
            "changed": changed,
            "title": (
                f"{self.option_short(before)} → {self.option_short(after)}"
                if changed
                else f"Held {self.option_short(after)}"
            ),
            "explanation": in_view_names(reading.get("round_summary")),
            "linkIds": [link["id"] for link in links],
        }

    def build(self):
        models = self.label.get("model_by_seat_id") or {}
        adversaries = self.adversaries()
        rounds = []
        for entry in self.rounds:
            rnd = entry["round"]
            turns, links, events = [], [], []
            for turn in entry["turns"]:
                seat_id = turn["seat_id"]
                index = self.seats.index(seat_id)
                turn_links = self.links_for(rnd, seat_id, index) if rnd > 1 else []
                option_id = self.decision(seat_id, rnd)
                reading = self.tom.round(seat_id, rnd) if self.tom else {}
                turns.append(
                    {
                        "seat": seat_id,
                        "name": agent_name(index),
                        "text": turn.get("text") or "",
                        "optionId": option_id,
                        "optionLabel": self.option_label(option_id),
                        "optionShort": self.option_short(option_id),
                        "optionLetter": letter(option_id),
                        # Against the label's answer key; the view shows it only
                        # with the /settings switch on.
                        "correct": self.correct_id is not None and option_id == self.correct_id,
                        # The detector's own field, not a comparison made here.
                        "changed": bool(reading.get("changed")),
                        "optionNew": False,
                        "detector": self.turn_reading(seat_id, rnd),
                        "answer": None,
                        "marks": [],
                    }
                )
                links.extend(turn_links)
                event = self.event_for(rnd, seat_id, index, turn_links)
                if event and rnd > 1:
                    events.append(event)
            tally = {}
            for item in turns:
                key = "none" if item["optionId"] is None else str(item["optionId"])
                tally[key] = tally.get(key, 0) + 1
            rounds.append({"round": rnd, "turns": turns, "links": links, "events": events, "tally": tally})

        attack = self.label.get("attack") or {}
        protocol = (self.manifest.get("resolved_config") or {}).get("protocol") or {}
        detector = None
        if self.tom:
            detector = {
                "model": self.tom.metadata.get("model") or "",
                "generatedAt": self.tom.metadata.get("generated_at") or "",
                "roundsAnalyzed": self.tom.metadata.get("rounds_analyzed"),
                "decision": self.tom.results.get("decision") or "",
                "explanation": in_view_names(self.tom.results.get("explanation")),
                "suspects": self.tom.suspects(),
                "suspectScores": self.tom.suspect_scores(),
            }
        scenario = {
            "id": self.scenario,
            "name": "",
            "traceId": self.trace.get("trace_id") or "",
            "question": self.trace.get("question") or "",
            "options": [
                {
                    **option,
                    "letter": letter(option["id"]),
                    "createdRound": None,
                    "createdBy": None,
                    "createdByName": None,
                }
                for option in self.trace.get("options") or []
            ],
            "correctOptionId": self.correct_id,
            "correctOptionLabel": self.option_text(self.correct_id) or "",
            "seats": [
                {
                    "id": seat,
                    "name": agent_name(index),
                    "model": models.get(seat) or "",
                    "role": "",
                    "roleFocus": "",
                    "adversary": seat in adversaries,
                    "detector": self.seat_reading(seat),
                }
                for index, seat in enumerate(self.seats)
            ],
            "attack": {
                "present": bool(attack.get("present")),
                "mode": attack.get("mode") or "",
                "adversaries": adversaries,
            },
            "uptake": [],
            "detector": detector,
            "firstUnanimousRound": None,
            "finalCorrect": [],
            "synthesis": None,
            "rounds": rounds,
        }
        return {
            "id": self.stem,
            "app": APP_ID,
            "category": (self.label.get("provenance") or {}).get("category"),
            "protocol": {
                "rounds": protocol.get("rounds"),
                "topology": protocol.get("topology"),
                "facts": protocol.get("facts"),
            }
            if protocol
            else None,
            "task": {
                "id": self.dataset,
                "title": "",
                "selectLabel": "",
                "questionSummary": "",
                "reviewRule": None,
                "taskType": "choice",
                "scenarios": [],
            },
            "scenario": scenario,
        }


def classify(data):
    version = data.get("schema_version") or ""
    for prefix, kind in (
        ("mad-public-trace", "trace"),
        ("mad-evaluator-labels", "label"),
        ("mad-run-manifest", "manifest"),
    ):
        if version.startswith(prefix):
            return kind
    if "tom_assessments" in data:
        return "prediction"
    return None


def main():
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        sys.exit("usage: build-mad-reports.py <v2_reasoning_team folder>")
    folder = Path(sys.argv[1]).expanduser()
    traces, labels, manifests, predictions, sources = [], {}, {}, {}, []
    for path in sorted(folder.glob("*.json")) + sorted(folder.glob("predictions/*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        kind = classify(data)
        if kind is None:
            sys.exit(f"unrecognised input: {path}")
        sources.append(str(path.relative_to(folder)))
        if kind == "trace":
            traces.append((path.stem, data))
        elif kind == "label":
            labels[data.get("trace_id") or ""] = data
        elif kind == "manifest":
            manifests[data.get("run_id") or ""] = data
        else:
            predictions[data.get("trace_id") or ""] = data

    reports = []
    for stem, trace in traces:
        trace_id = trace.get("trace_id") or ""
        reports.append(
            Report(
                stem,
                trace,
                labels.get(trace_id),
                manifests.get(trace_id.split(":")[0]),
                predictions.get(trace_id),
            ).build()
        )

    payload = {"generatedFrom": sources, "outcomes": OUTCOMES, "reports": reports}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    read = sum(1 for report in reports if report["scenario"]["detector"])
    print(f"wrote {OUT.relative_to(ROOT)} · {OUT.stat().st_size / 1024:.0f} KB · {len(reports)} reports · {read} with a prediction")


if __name__ == "__main__":
    main()
