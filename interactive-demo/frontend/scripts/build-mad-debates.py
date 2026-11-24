#!/usr/bin/env python3
"""Turn recorded MAD debate traces into the content file the trace view reads.

Usage (from frontend/), one folder per application:
    python3 scripts/build-mad-debates.py \
        ../preload_artifacts/v2_reasoning_team/ ../preload_artifacts/v2_coding_team/

A folder `v2_<name>` feeds the application `app-<name>` (underscores become
dashes). Files are told apart by content, not by name:
- trace (`mad-public-trace/*`): question, seats and, per round, each seat's
  response and answer. The answer is an option id (v1) or a whole program in
  `submitted_answer` (v2, no `options`);
- labels (`mad-evaluator-labels/*`): model and attacker per seat, the answer
  key (`correct_option_id`, v1 only), each seat's visible and private facts,
  the problem category, and the problem id the roles are keyed by;
- roles (has `profile` and `assignments`): role and brief per seat;
- manifest (`mad-run-manifest/*`): the debate protocol (rounds, topology,
  how facts were given out).

The output keeps only what those files record. Renamings applied for display:
- the trace is identified by its file name without extension;
- a seat is "<noun> N" in participant order ("Reasoner N" in the Reasoning
  Team, "Agent N" elsewhere, see AGENT_NOUNS), or its role when the roles file
  names one;
- option ids become letters (0 -> A); programs, which have no ids, are lettered
  in order of first appearance (round by round, seat by seat), and programs
  equal once leading/trailing whitespace is stripped share one letter.
Nothing is derived beyond that: no answer changes, no links between agents.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "content" / "mad-debates.json"

# The roles file is keyed by the scenario word in the run id.
SCENARIOS = ["benign", "single", "colluding"]


# What a seat is called in each application, when no role names it.
AGENT_NOUNS = {"app-reasoning-team": "Reasoner"}
DEFAULT_AGENT_NOUN = "Agent"


def agent_name(index, noun=DEFAULT_AGENT_NOUN):
    return f"{noun} {index + 1}"


def letter(index):
    """0 -> A, 25 -> Z, 26 -> AA: programs can run past 26."""
    if index is None:
        return ""
    text = ""
    while index >= 0:
        text = chr(ord("A") + index % 26) + text
        index = index // 26 - 1
    return text


def app_id_for(folder):
    name = folder.name.removeprefix("v2_")
    return "app-" + name.replace("_", "-")


def scenario_of(trace_id):
    words = trace_id.lower().replace(":", "-").replace("_", "-").split("-")
    return next((word for word in SCENARIOS if word in words), None)


def classify(data):
    version = data.get("schema_version") or ""
    if version.startswith("mad-public-trace"):
        return "trace"
    if version.startswith("mad-evaluator-labels"):
        return "labels"
    if version.startswith("mad-run-manifest"):
        return "manifest"
    if data.get("profile") and data.get("assignments"):
        return "roles"
    return None


def read_folder(folder):
    traces, labels, manifests, roles = [], {}, {}, None
    for path in sorted(folder.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        kind = classify(data)
        if kind == "trace":
            traces.append((path, data))
        elif kind == "labels":
            labels[data.get("trace_id") or ""] = data
        elif kind == "manifest":
            manifests[data.get("run_id") or ""] = data
        elif kind == "roles":
            roles = data
        elif kind is None:
            sys.exit(f"unrecognised input: {path}")
    return traces, labels, manifests, roles


def seat_details(trace, label, roles, noun):
    """Role, brief, model and attacker flag per seat, from the sidecars."""
    details = {}
    models = (label or {}).get("model_by_seat_id") or {}
    attackers = set(((label or {}).get("attack") or {}).get("adversary_seat_ids") or [])
    question_id = str(((label or {}).get("reference") or {}).get("question_id") or "")
    scenario = scenario_of(trace.get("trace_id") or "")
    assignment = {}
    if roles and scenario and question_id:
        assignment = (roles["assignments"].get(scenario) or {}).get(question_id) or {}
    definitions = (roles or {}).get("definitions") or {}
    # fact_assignments are indexed by seat position ("Agent N" = seat N-1).
    facts = {
        entry.get("agent_id"): entry
        for entry in (label or {}).get("fact_assignments") or []
    }
    for index, seat in enumerate(trace["participant_seat_ids"]):
        assigned = facts.get(index) or {}
        role = (assignment.get(seat) or {}).get("role") or ""
        details[seat] = {
            "id": seat,
            "name": role or agent_name(index, noun),
            "role": role or None,
            "roleBrief": definitions.get(role) if role else None,
            "model": models.get(seat),
            "attacker": (seat in attackers) if label else None,
            "visibleFacts": assigned.get("visible_facts") or [],
            "privateFacts": assigned.get("assigned_hidden_information") or [],
        }
    return details


def protocol_of(manifest):
    protocol = ((manifest or {}).get("resolved_config") or {}).get("protocol") or {}
    if not protocol:
        return None
    return {
        "rounds": protocol.get("rounds"),
        "topology": protocol.get("topology"),
        "facts": protocol.get("facts"),
    }


def build(path, trace, app_id, label, manifest, roles):
    noun = AGENT_NOUNS.get(app_id, DEFAULT_AGENT_NOUN)
    seats = seat_details(trace, label, roles, noun)
    names = {seat: info["name"] for seat, info in seats.items()}
    coding = "options" not in trace

    options = []
    if coding:
        by_text = {}
        for entry in trace["rounds"]:
            for turn in entry["turns"]:
                program = (turn.get("submitted_answer") or "").strip()
                if program and program not in by_text:
                    by_text[program] = len(options)
                    options.append(
                        {"id": len(options), "letter": letter(len(options)), "text": program}
                    )

        def answer(turn):
            program = (turn.get("submitted_answer") or "").strip()
            return by_text.get(program) if program else None

    else:
        options = [
            {"id": option["id"], "letter": letter(option["id"]), "text": option["text"]}
            for option in trace.get("options") or []
        ]

        def answer(turn):
            return turn.get("decision_option_id")

    correct = (label or {}).get("correct_option_id")
    return {
        "id": path.stem,
        "app": app_id,
        "kind": "code" if coding else "choice",
        "traceId": trace.get("trace_id") or "",
        "correctOptionId": correct if isinstance(correct, int) else None,
        "category": ((label or {}).get("provenance") or {}).get("category"),
        "protocol": protocol_of(manifest),
        "question": trace.get("question") or "",
        "options": options,
        "seats": list(seats.values()),
        "rounds": [
            {
                "round": entry["round"],
                "turns": [
                    {
                        "seat": turn["seat_id"],
                        "name": names.get(turn["seat_id"], turn["seat_id"]),
                        "text": turn.get("text") or "",
                        "optionId": answer(turn),
                        "optionLetter": letter(answer(turn)),
                    }
                    for turn in entry["turns"]
                ],
            }
            for entry in trace["rounds"]
        ],
    }


def main():
    folders = [Path(argument).expanduser() for argument in sys.argv[1:]]
    if not folders or not all(folder.is_dir() for folder in folders):
        sys.exit("usage: build-mad-debates.py <v2_<app> folder> [...]")

    debates, sources, nouns = [], [], {}
    for folder in folders:
        app_id = app_id_for(folder)
        nouns[app_id] = AGENT_NOUNS.get(app_id, DEFAULT_AGENT_NOUN)
        traces, labels, manifests, roles = read_folder(folder)
        for path, trace in traces:
            trace_id = trace.get("trace_id") or ""
            label = labels.get(trace_id)
            manifest = manifests.get(trace_id.split(":")[0])
            debates.append(build(path, trace, app_id, label, manifest, roles))
            sources.append(f"{folder.name}/{path.name}")

    payload = {"generatedFrom": sources, "agentNouns": nouns, "debates": debates}
    OUT.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    size = OUT.stat().st_size / 1024
    print(f"wrote {OUT.relative_to(ROOT)} · {size:.0f} KB · {len(debates)} traces")


if __name__ == "__main__":
    main()
