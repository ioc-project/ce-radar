#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""A fake CFN API for registration tests, injected as an ``httpx`` transport."""

import json

import httpx

CE_ID = "6f1c7a52-3b84-4f0e-9d2a-0c5b8e1a7d11"
CFN_ID = "cfn-test-1"


def created(ce_id: str = CE_ID, cfn_id: str = CFN_ID) -> httpx.Response:
    return httpx.Response(
        201,
        json={
            "ce_id": ce_id,
            "cfn_id": cfn_id,
            "name": "n",
            "version": "v",
            "ce_type": "DETECTIVE",
            "enforcing_url": "u",
            "enforcing_endpoint": "e",
            "enabled": True,
            "status": "registered",
        },
    )


def conflict(existing: str | None = CE_ID, *, nested: bool = False) -> httpx.Response:
    if existing is None:
        return httpx.Response(409, json={"detail": "exists"})
    body = {"detail": {"existing_ce_id": existing}} if nested else {"existing_ce_id": existing}
    return httpx.Response(409, json=body)


def updated(ce_id: str = CE_ID, cfn_id: str = CFN_ID) -> httpx.Response:
    return httpx.Response(200, json={"id": ce_id, "cfn_id": cfn_id})


class FakeCfn:
    """Replies to POST and PATCH from queues (the last reply repeats); records every request."""

    def __init__(self, post=None, patch=None, *, handler=None):
        self.post = list(post or [])
        self.patch = list(patch or [])
        self.requests: list[httpx.Request] = []
        self._handler = handler
        self.transport = httpx.MockTransport(self)

    def __call__(self, request: httpx.Request):
        self.requests.append(request)
        if self._handler is not None:
            return self._handler(request)
        queue = self.post if request.method == "POST" else self.patch
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(reply, Exception):
            raise reply
        return reply

    def bodies(self, method: str) -> list[dict]:
        return [json.loads(r.content) for r in self.requests if r.method == method]

    def calls(self, method: str) -> int:
        return len([r for r in self.requests if r.method == method])


def sample_mas():
    return {
        "id": "mas-one",
        "workspace_id": "workspace-one",
        "name": "Trip planner",
        "description": "Plans a journey.",
        "agents": [
            {"agent_id": "moderator", "name": "Moderator", "description": "Routes questions."},
            {"agent_id": "reader", "name": None, "description": None},
        ],
        "topology_sources": {
            "provided": {"status": "available"},
            "observed": {"status": "disabled"},
        },
        "topologies": [
            {
                "source": "provided",
                "completeness": "partial",
                "nodes": [
                    {"id": "entry", "type": "start"},
                    {"id": "moderator"},
                    {"id": "reader", "tool_ids": ["read"]},
                    {"id": "exit", "type": "end"},
                ],
                "edges": [
                    {"source": "entry", "target": "moderator"},
                    {
                        "source": "moderator",
                        "target": "reader",
                        "interaction_type": "delegation",
                        "conditional": True,
                    },
                ],
            }
        ],
        "tools": [
            {
                "tool_id": "read",
                "definition": {
                    "name": "native_read",
                    "description": "Read a document.\n\nArgs:\n    file: its path",
                    "inputSchema": {"secret-schema-marker": True},
                    "outputSchema": {"secret-output-marker": True},
                },
                "provider": {"mcp_server_name": "documents", "native_tool_name": "native_read"},
                "source_snapshot": {"secret-snapshot-marker": True},
                "provenance": {"secret-provenance-marker": True},
            }
        ],
        "config": {"secret-config-marker": True},
        "metadata": {"secret-metadata-marker": True},
    }
