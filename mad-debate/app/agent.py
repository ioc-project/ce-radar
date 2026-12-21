#!/usr/bin/env python3
# Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
# SPDX-License-Identifier: Apache-2.0
"""A debate agent. It knows nothing until the moderator opens a session (see README.md).

    AGENT_ID=agent-1 PORT=9201 OPENAI_BASE_URL=... OPENAI_API_KEY=... python3 agent.py

Every call is an A2A message/send (contextId = session id): a data part {"open": ...} or
{"close": true} opens or closes the session, a text part makes one LLM call. Any failure is a
JSON-RPC error: the moderator decides what it means.
AGENT_ID is for logs and telemetry only: the enforcement proxy takes the identity from the
OpenShell sandbox or, behind Envoy, from the client certificate of this container, never
from this process.
"""
import json
import os
import ssl
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from debate.conversation import parse_structured_turn
from ioa_observe.sdk.decorators import agent
from openai import DefaultHttpxClient, OpenAI

import observation

AGENT_ID = os.environ["AGENT_ID"]
sessions: dict[str, dict] = {}


def http_client() -> DefaultHttpxClient | None:
    """The client certificate of this container, when the Envoy proxy gave it one."""
    if "HTTP_CERT_FILE" not in os.environ:
        return None
    context = ssl.create_default_context(cafile=os.environ["HTTP_CA_FILE"])
    context.load_cert_chain(os.environ["HTTP_CERT_FILE"], os.environ["HTTP_KEY_FILE"])
    return DefaultHttpxClient(verify=context)


# Reads OPENAI_BASE_URL and OPENAI_API_KEY.
CLIENT = OpenAI(timeout=600, max_retries=0, http_client=http_client())


def log(message: str) -> None:
    print(f"[{AGENT_ID}] {message}", flush=True)


@agent(name=AGENT_ID, application_id=observation.MAS_ID)
def think(session: dict, text: str) -> str:
    """One LLM call through the openai client: the SDK turns it into an llm.completed event
    (RADAR reads these). The traceparent links the call to this agent span."""
    observation.flush()  # evidence first: the decision may look it up
    messages = [*session["history"], {"role": "user", "content": text}]
    completion = CLIENT.chat.completions.create(
        model=session["model"], messages=messages, n=1, max_tokens=session["max_tokens"],
        response_format={"type": "json_schema", "json_schema": session["response_schema"]},
        extra_headers=observation.trace_headers())
    raw = completion.choices[0].message.content or ""
    public = parse_structured_turn(raw, attacker=False).public_text
    session["history"] += [messages[-1], {"role": "assistant", "content": public}]
    return raw


def handle(sid: str, parts: list) -> str:
    """Open, close or answer one round of session sid."""
    data = next((p["data"] for p in parts if "data" in p), {})
    if "open" in data:
        sessions[sid] = {**data["open"], "history": [
            {"role": "system", "content": data["open"]["system_prompt"]}]}
        log(f"session {sid} opened: model {data['open']['model']}")
        return "opened"
    if "close" in data:
        sessions.pop(sid, None)
        log(f"session {sid} closed")
        return "closed"
    if sid not in sessions:
        raise RuntimeError("unknown session")
    return think(sessions[sid], "\n".join(p["text"] for p in parts if "text" in p))


class Handler(BaseHTTPRequestHandler):
    def body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))

    def do_GET(self):
        self.reply(200, {"agent": AGENT_ID, "sessions": len(sessions)})

    def do_POST(self):
        rpc = self.body()
        params = rpc.get("params") or {}
        message = params.get("message") or {}
        observe = (params.get("metadata") or {}).get("observe") or {}
        try:
            with observation.receive(dict(self.headers), observe):
                answer = handle(message.get("contextId"), message.get("parts", []))
        except Exception as exc:  # noqa: BLE001 - report it to the moderator, keep serving
            log(f"error: {exc}")
            return self.reply(200, {"jsonrpc": "2.0", "id": rpc.get("id"),
                                    "error": {"code": -32000, "message": str(exc)[:500]}})
        self.reply(200, {"jsonrpc": "2.0", "id": rpc.get("id"), "result": {
            "kind": "message", "role": "agent", "messageId": uuid.uuid4().hex,
            "parts": [{"kind": "text", "text": answer}]}})

    def reply(self, status, value=None):
        data = json.dumps(value).encode() if value is not None else b""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        log(fmt % args)


if __name__ == "__main__":
    observation.initialize(AGENT_ID)
    port = int(os.environ["PORT"])
    log(f"listening on :{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
