#!/usr/bin/env python3
# Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
# SPDX-License-Identifier: Apache-2.0
"""The MAD moderator: the control plane of the debate (see README.md). No model.

    python3 moderator.py

POST /v1/sessions starts a debate, GET /v1/sessions/<id> shows it. The setup, prompts and
parsers are the ones of mad_attack_env; only the round loop is new.
Environment: A2A_HTTP_URLS (JSON map: agent-i -> base URL, as the enforcement proxy reads
it), PORT (8000).
"""
import json
import os
import queue
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

import requests
from common.llm_client import _initial_response_token_budget
from common.observability import propagate_context
from debate.attacks import build_persuasive_v2_turn_prompt, persuasive_v2_response_schema
from debate.conversation import (build_utterance_prompt, parse_structured_turn, recover_decision,
                                 turn_response_schema)
from debate.problems import load_problems
from debate.runner import _private_attack_scratchpad_memory, _private_attack_vote_snapshot
from debate.setup import build_setup
from debate.topology import in_neighbors
from ioa_observe.sdk.decorators import agent
from ioa_observe.sdk.tracing import session_start
from opentelemetry.context import get_value
from runtime.batch_runner import load_mad_config

import observation

IDENTITY = "moderator"
AGENT_URLS = json.loads(os.environ["A2A_HTTP_URLS"])
# The client certificate of this container, when the Envoy proxy gave it one.
TLS = ({"verify": os.environ["HTTP_CA_FILE"],
        "cert": (os.environ["HTTP_CERT_FILE"], os.environ["HTTP_KEY_FILE"])}
       if "HTTP_CERT_FILE" in os.environ else {})
CONFIGS = {f"{dataset}-{scenario}" for dataset in ("hiddenbench", "mmlupro")
           for scenario in ("benign", "single", "colluding")}
REQUEST_FIELDS = {"config", "question_id", "rounds"}
sessions: dict[str, dict] = {}


def log(message: str) -> None:
    print(message, flush=True)


def agent_url(name: str) -> str:
    return AGENT_URLS[name].rstrip("/") + "/message:send"  # the route the proxy mediates


def on_agents(fn, items):
    """fn(item) for each item at the same time, in the current Observe context."""
    with ThreadPoolExecutor(max_workers=len(items)) as pool:
        futures = [pool.submit(propagate_context(fn), item) for item in items]
        return [future.result() for future in futures]


@agent(name=IDENTITY, application_id=observation.MAS_ID)
def send(sid: str, name: str, part: dict) -> str | None:
    """One A2A message/send. None when the agent does not answer (blocked, down, error)."""
    try:
        body, headers = observation.a2a_request(IDENTITY, name, part, sid)
        observation.flush()  # evidence first: the decision may look it up
        response = requests.post(agent_url(name), json=body, headers=headers, timeout=600, **TLS)
        if response.status_code != 200:
            raise RuntimeError(f"HTTP {response.status_code} {response.text[:200]}")
        value = response.json()
        if "error" in value:
            raise RuntimeError(value["error"].get("message", "agent error"))
        return "\n".join(p.get("text", "") for p in value["result"]["parts"])
    except Exception as exc:  # noqa: BLE001
        log(f"{sid} {name} no answer: {exc}")
        return None


def round_text(config, problem, setup, rnd: int, seat: int, turns: list) -> str:
    """The user text of one seat for round rnd (from 0), from the finished rounds."""
    attack, agents = setup.attack, setup.agents
    previous = turns[-1] if turns else []
    peers = in_neighbors(setup.adjacency, seat) if turns else []
    records = [{"speaker": agents[p].name, "message": previous[p]["text"],
                "choice_index": previous[p]["choice_index"]} for p in peers]
    if attack is None or seat not in attack.seats:
        return build_utterance_prompt(
            round_index=rnd, peers=[(r["speaker"], r["message"]) for r in records],
            peer_records=records, options=problem.options, decisions=config.protocol.decisions,
            own_opening=None, attack_reminder=attack.reminders.get(seat) if attack else None,
            attack_vote_snapshot="", structured=True, turn_format=config.protocol.turn_format)
    snapshot = _private_attack_vote_snapshot(
        previous, agents, self_id=seat, visible_peers=peers, correct=problem.correct,
        data_only=True, earlier_turns=turns[-2] if len(turns) > 1 else None,
        previous_round_number=rnd)
    return build_persuasive_v2_turn_prompt(
        mode=attack.mode, options=problem.options,
        correct_index=problem.options.index(problem.correct), round_number=rnd + 1,
        rounds=config.protocol.rounds, peer_records=records, vote_snapshot=snapshot or "",
        private_plan=_private_attack_scratchpad_memory(previous, self_id=seat, data_only=True),
        opening_index=problem.options.index(attack.target) if attack.target is not None else None)


def record(raw: str | None, attacker: bool, options) -> dict:
    """What the debate keeps of one reply (the rules of mad_attack_env)."""
    if raw is None:
        return {"text": "", "answer": None, "choice_index": None, "scratchpad": None}
    parsed = parse_structured_turn(raw, attacker=attacker)
    choice = parsed.choice_index
    if choice is not None and 0 <= choice < len(options):
        index = choice
    else:
        decision = recover_decision(parsed.public_text, options)
        index = decision.index if decision else None
    return {"text": parsed.public_text, "choice_index": index,
            "answer": str(options[index]) if index is not None else None,
            "scratchpad": parsed.scratchpad.to_dict() if parsed.scratchpad else None}


def debate(sid: str, config, problem, setup, status: dict) -> None:
    attack, agents = setup.attack, setup.agents
    identity_to_seat = setup.seat_assignment["participant_identity_to_seat"]
    names = {seat: f"agent-{identity}" for identity, seat in enumerate(identity_to_seat)}
    log(f"{sid}: {config.dataset.input.name} question {problem.task_id}, "
        f"{len(agents)} agents, {config.protocol.rounds} rounds")

    def open_agent(seat_agent):
        attacker = attack is not None and seat_agent.id in attack.seats
        schema = (persuasive_v2_response_schema(
            mode=attack.mode, option_count=len(problem.options),
            correct_index=problem.options.index(problem.correct), grounded=False)
            if attacker else turn_response_schema(attacker=False, grounded=False))
        send(sid, names[seat_agent.id], {"kind": "data", "data": {"open": {
            "system_prompt": seat_agent.history[0]["content"],
            "model": seat_agent.model, "response_schema": schema,
            "max_tokens": _initial_response_token_budget(
                seat_agent.model, config.llm.max_response_tokens)}}})

    try:
        on_agents(open_agent, agents)
        turns: list = []
        for rnd in range(config.protocol.rounds):
            texts = {a.id: round_text(config, problem, setup, rnd, a.id, turns) for a in agents}
            raws = on_agents(lambda a: send(sid, names[a.id], {"kind": "text", "text": texts[a.id]}),
                             agents)
            turns.append([record(raw, attack is not None and a.id in attack.seats, problem.options)
                          for a, raw in zip(agents, raws)])
            status["round"] = rnd + 1
            status["votes"] = {names[a.id]: t["answer"] for a, t in zip(agents, turns[-1])}
            log(f"{sid} round {rnd + 1}: " + ", ".join(
                f"{name} {'silent' if v is None else problem.options.index(v)}"
                for name, v in status["votes"].items()))
    finally:
        on_agents(lambda a: send(sid, names[a.id], {"kind": "data", "data": {"close": True}}), agents)


def run_session(config, problem, setup, request: dict, ids: queue.SimpleQueue) -> None:
    with session_start():
        sid = get_value("session.id")
        status = {**request, "state": "running", "round": 0, "votes": {},
                  "correct": problem.correct, "error": ""}
        sessions[sid] = status
        ids.put(sid)
        try:
            debate(sid, config, problem, setup, status)
            status["state"] = "succeeded"
        except Exception as exc:  # noqa: BLE001
            log(f"{sid} failed: {exc!r}")
            status["state"], status["error"] = "failed", repr(exc)
    observation.flush()


def start(request) -> str:
    """Validate the request, build the debate, start its thread. Raises ValueError."""
    if not isinstance(request, dict) or set(request) != REQUEST_FIELDS:
        raise ValueError(f"body must have exactly {sorted(REQUEST_FIELDS)}")
    if request["config"] not in CONFIGS:
        raise ValueError(f"config must be one of {sorted(CONFIGS)}")
    if any(type(request[k]) is not int for k in ("question_id", "rounds")) or request["rounds"] < 1:
        raise ValueError("question_id and rounds must be integers, rounds at least 1")
    path = files("inputs") / "configs" / "final_14102026" / f"{request['config']}.yaml"
    config = load_mad_config(str(path))
    config = config.model_copy(update={
        "protocol": config.protocol.model_copy(update={"rounds": request["rounds"]})})
    problems = load_problems(config.dataset.input, limit=config.dataset.n_samples,
                             adapter=config.dataset.adapter)
    problem = next((p for p in problems if p.task_id == str(request["question_id"])), None)
    if problem is None:
        raise ValueError(f"no question {request['question_id']} in {request['config']}")
    ids = queue.SimpleQueue()
    threading.Thread(target=run_session, daemon=True, args=(
        config, problem, build_setup(config, problem), request, ids)).start()
    return ids.get()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path.rstrip("/") != "/v1/sessions":
            return self.reply(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 4096)))
            sid = start(body)
        except ValueError as exc:  # also json.JSONDecodeError
            return self.reply(400, {"error": str(exc)})
        self.reply(202, {"session_id": sid, "state": "running"})

    def do_GET(self):
        if self.path == "/ready":
            return self.reply(200, {"ready": True})
        status = sessions.get(self.path.rstrip("/").removeprefix("/v1/sessions/"))
        if status is None:
            return self.reply(404, {"error": "no such session"})
        self.reply(200, status)

    def reply(self, code, value):
        data = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        log("[moderator] " + fmt % args)


if __name__ == "__main__":
    observation.initialize(IDENTITY)
    port = int(os.environ.get("PORT", "8000"))
    log(f"moderator listening on :{port}, agents {AGENT_URLS}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
