# Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
# SPDX-License-Identifier: Apache-2.0
"""Observe SDK wiring shared by the moderator and the agents.

The SDK only records what happened. It decides nothing: blocking belongs to the
enforcement point on the network path (OpenShell middleware or Envoy).
"""
import json
import os
import uuid
from contextlib import contextmanager

from ioa_observe.sdk import Observe
from ioa_observe.sdk.instruments import Instruments
from ioa_observe.sdk.tracing import set_session_id
from ioa_observe.sdk.tracing.pre_call_events import emit_tool_started_before_send
from ioa_observe.sdk.tracing.topology import emit_topology_event
from opentelemetry import trace
from opentelemetry.context import attach, detach, get_value
from opentelemetry.propagate import extract, inject

MAS_ID = os.environ.get("MAS_ID", "mad-debate")


def initialize(identity: str) -> None:
    Observe.init(MAS_ID, api_endpoint=os.environ.get("OTLP_HTTP_ENDPOINT", "http://localhost:4318"),
                 instruments={Instruments.OPENAI, Instruments.REQUESTS, Instruments.URLLIB3},
                 resource_attributes={"mas.id": MAS_ID, "agent.id": identity})


@contextmanager
def receive(headers: dict, observe: dict):
    """Restore the sender's W3C context and Observe session for one request."""
    token = attach(extract(headers))
    try:
        if observe.get("session_id"):
            set_session_id(observe["session_id"], traceparent=headers.get("traceparent"))
        yield
    finally:
        detach(token)


def a2a_request(source: str, target: str, part: dict, context_id: str) -> tuple[dict, dict]:
    """A JSON-RPC A2A message/send with the Observe carrier in params.metadata.observe.

    part is the one message part: {"kind": "text", "text": ...} for a round, or
    {"kind": "data", "data": ...} to open or close a session. context_id is the A2A
    conversation: here, the session id.
    Emits the SDK pre-call events first, so the evidence exists before the send.
    Returns (body, headers).
    """
    session_id = get_value("session.id")
    if not session_id or not trace.get_current_span().get_span_context().is_valid:
        raise RuntimeError("Observe session/activity unavailable")
    message = {"kind": "message", "role": "user", "messageId": uuid.uuid4().hex,
               "contextId": context_id, "parts": [part]}
    text = part.get("text") or json.dumps(part["data"], sort_keys=True)
    sent = emit_topology_event("a2a.message.sent", session_id=session_id, include_snapshot=True,
                               source=source, target=target, operation="send_message",
                               message_id=message["messageId"], protocol="a2a",
                               message_input=json.dumps(message, sort_keys=True))
    if not sent or not sent.get("event.id"):
        raise RuntimeError("Observe pre-call event unavailable")
    emit_tool_started_before_send(session_id, f"a2a_message:{target}", text,
                                  call_id=message["messageId"], agent_name=source,
                                  parent_event_id=sent["event.id"])
    headers: dict = {}
    inject(headers)
    observe = {"session_id": session_id, "event.id": sent["event.id"],
               "source_agent": source, "target_agent": target, **headers}
    body = {"jsonrpc": "2.0", "id": uuid.uuid4().hex, "method": "message/send",
            "params": {"message": message, "metadata": {"observe": observe}}}
    return body, headers


def trace_headers() -> dict:
    """W3C traceparent for the current span, for plain HTTP calls such as the LLM."""
    headers: dict = {}
    inject(headers)
    return headers


def flush() -> None:
    from opentelemetry._logs import get_logger_provider
    for provider in (get_logger_provider(), trace.get_tracer_provider()):
        if hasattr(provider, "force_flush"):
            provider.force_flush(timeout_millis=5000)
