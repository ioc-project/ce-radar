#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""POST notification endpoint: CFN pings the CE when a multi-agent system (MAS) changes.

The body is acknowledged at once. When a CFN URL is configured, the MAS details are then pulled
from CFN in the background and a summary is logged. A failed lookup is only a warning.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import asdict
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ioc_ce_security_detections.callback import is_json, read_capped
from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.events import ValidationIssue
from ioc_ce_security_detections.metrics import Metrics

logger = logging.getLogger(__name__)

LOOKUP_TIMEOUT_SECONDS = 5.0
MAS_PATH = "/api/multi-agentic-systems"


def _text(value: Any, *, first_line: bool = False) -> str:
    if value is None:
        return "not supplied"
    if not isinstance(value, (str, int, float, bool)):
        return "not supplied"
    lines = str(value).splitlines()
    if first_line:
        value = next((line for line in lines if line.strip()), "")
    return " ".join(str(value).split()) or "not supplied"


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _section(lines: list[str], title: str, value: Any, indent: str = "  ") -> list[Any]:
    if not isinstance(value, list):
        lines.append(f"{indent}{title}: not supplied")
        return []
    if not value:
        lines.append(f"{indent}{title}: none")
    else:
        lines.append(f"{indent}{title} ({len(value)}):")
    return value


def format_mas_summary(mas: Any) -> str:
    """Readable inventory/graph summary without config, schemas or raw snapshots."""
    mas = _object(mas)
    lines = [
        f"[Notification] MAS details: id={_text(mas.get('id'))} "
        f"name={_text(mas.get('name'))} workspace_id={_text(mas.get('workspace_id'))}",
        f"  Description: {_text(mas.get('description'))}",
    ]
    for item in _section(lines, "Agents", mas.get("agents")):
        agent = _object(item)
        lines.append(
            f"    id={_text(agent.get('agent_id'))} | name={_text(agent.get('name'))} "
            f"| description={_text(agent.get('description'))}"
        )

    sources = mas.get("topology_sources")
    if isinstance(sources, dict):
        statuses = ", ".join(
            f"{_text(source)}={_text(_object(state).get('status'))}"
            for source, state in sources.items()
        )
        lines.append(f"  Topology sources: {statuses or 'none'}")
    else:
        lines.append("  Topology sources: not supplied")

    for item in _section(lines, "Topologies", mas.get("topologies")):
        graph = _object(item)
        lines.append(
            f"    source={_text(graph.get('source'))} "
            f"completeness={_text(graph.get('completeness'))}"
        )
        for item in _section(lines, "Nodes", graph.get("nodes"), indent="      "):
            node = _object(item)
            node_type = node.get("type") or "agent"
            assignment = ""
            if node_type == "agent":
                tool_ids = node.get("tool_ids")
                tools = (
                    (", ".join(_text(tool_id) for tool_id in tool_ids) or "none")
                    if isinstance(tool_ids, list)
                    else "not supplied"
                )
                assignment = f" | tools={tools}"
            lines.append(f"        {_text(node.get('id'))} ({_text(node_type)}){assignment}")
        for item in _section(lines, "Edges", graph.get("edges"), indent="      "):
            edge = _object(item)
            annotations = []
            if edge.get("interaction_type"):
                annotations.append(_text(edge["interaction_type"]))
            if edge.get("conditional") is True:
                annotations.append("conditional")
            suffix = f" ({', '.join(annotations)})" if annotations else ""
            lines.append(
                f"        {_text(edge.get('source'))} -> {_text(edge.get('target'))}{suffix}"
            )

    for item in _section(lines, "Tools", mas.get("tools")):
        tool = _object(item)
        definition = _object(tool.get("definition"))
        lines.append(
            f"    id={_text(tool.get('tool_id'))} | name={_text(definition.get('name'))} "
            f"| description={_text(definition.get('description'), first_line=True)}"
        )
        provider = _object(tool.get("provider"))
        if provider:
            lines.append(
                f"      MCP binding: server={_text(provider.get('mcp_server_name'))} "
                f"tool={_text(provider.get('native_tool_name'))}"
            )
    return "\n".join(lines)


def _supplied(value: Any) -> str | None:
    return value if isinstance(value, str) else None


async def _lookup(
    cfn_url: str, mas_id: str, transport: httpx.AsyncBaseTransport | None
) -> None:
    """Pull the MAS details and log a summary. Never raises; reasons are codes or class names."""
    url = f"{cfn_url}{MAS_PATH}/{quote(mas_id, safe='')}"
    try:
        async with asyncio.timeout(LOOKUP_TIMEOUT_SECONDS):
            async with httpx.AsyncClient(
                transport=transport, follow_redirects=False, timeout=LOOKUP_TIMEOUT_SECONDS
            ) as client:
                response = await client.get(url, params={"metadata": "true"})
        if response.status_code != 200:
            logger.warning("Notification lookup failed: HTTP %d", response.status_code)
            return
        summary = format_mas_summary(response.json())
    except TimeoutError:
        logger.warning("Notification lookup failed: timeout after %gs", LOOKUP_TIMEOUT_SECONDS)
        return
    except ValueError:
        logger.warning("Notification lookup failed: response is not JSON")
        return
    except httpx.HTTPError as exc:
        logger.warning("Notification lookup failed: connection error: %s", type(exc).__name__)
        return
    except Exception as exc:
        logger.warning("Notification lookup failed: unexpected error: %s", type(exc).__name__)
        return
    logger.info("%s", summary)


def _reject(status: int, reason: str, issue: ValidationIssue) -> JSONResponse:
    # Same body shape as the callback's rejections; these are not counted as callback rejections.
    logger.warning("Notification rejected: reason=%s", reason)
    body = {"status": "rejected", "reason": reason, "errors": [asdict(issue)]}
    return JSONResponse(body, status_code=status)


def register_notification(app: FastAPI, settings: Settings, metrics: Metrics) -> None:
    tasks: set[asyncio.Task[None]] = app.state.notification_tasks

    @app.post(settings.notification_path)
    async def notification(request: Request) -> JSONResponse:
        if not is_json(request.headers.get("content-type")):
            return _reject(
                415,
                "unsupported_media_type",
                ValidationIssue("", "content-type", "content type must be application/json"),
            )
        body = await read_capped(request, settings.max_body_bytes)
        if body is None:
            return _reject(
                413,
                "payload_too_large",
                ValidationIssue("", "size", "body exceeds the maximum allowed size"),
            )
        if not body:
            return _reject(400, "invalid_json", ValidationIssue("", "json", "body is empty"))
        try:
            payload = json.loads(body)
        except ValueError:  # includes UnicodeDecodeError
            return _reject(
                400, "invalid_json", ValidationIssue("", "json", "body is not valid JSON")
            )
        if not isinstance(payload, dict):
            return _reject(
                400, "invalid_json", ValidationIssue("", "type", "body must be a JSON object")
            )
        event_type = _supplied(payload.get("event_type"))
        mas_id = _supplied(payload.get("mas_id"))
        # %r escapes control characters in caller-supplied values.
        logger.info(
            "Notification received: event_type=%r mas_id=%r timestamp=%r",
            event_type,
            mas_id,
            _supplied(payload.get("timestamp")),
        )
        metrics.record_notification()
        if settings.cfn_url is not None and mas_id:
            task = asyncio.create_task(
                _lookup(settings.cfn_url, mas_id, app.state.cfn_transport),
                name="notification-lookup",
            )
            tasks.add(task)
            task.add_done_callback(tasks.discard)
        return JSONResponse({"status": "received"})
