#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Register a MAS declaration with the Cognition Fabric management API.

The same calls as ``make stack-mas-onboard`` (``scripts/bash/stack.sh``): list the workspaces
(unless one is given), ``POST`` the declaration, and on a 409 optionally ``PUT`` it over the
MAS of the same name. Standard library only. Errors carry the status and the API's ``detail``
but never the declaration body.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, NamedTuple

DEFAULT_TIMEOUT_SECONDS = 10.0


class MasRegistrationError(RuntimeError):
    """The declaration could not be registered."""


class MasRegistration(NamedTuple):
    """The outcome of a registration: a one-line summary and the MAS (application) id."""

    summary: str
    mas_id: str | None


def _call(method: str, url: str, body: bytes | None, timeout: float) -> tuple[int, Any]:
    """One JSON request; returns (status, parsed body or None). Raises on no connection."""
    request = urllib.request.Request(url, data=body, method=method)
    if body is not None:
        request.add_header("Content-Type", "application/json")
    request.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    except (urllib.error.URLError, OSError) as exc:
        raise MasRegistrationError(
            f"could not reach the management API at {url.split('/api/')[0]} "
            f"({type(exc).__name__}); is the stack running (make stack-up)?"
        ) from None
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, None


def _detail(payload: Any) -> str:
    return str(payload.get("detail", "")) if isinstance(payload, dict) else ""


def register_mas(
    mgmt_url: str,
    mas_file: str | Path,
    workspace_id: str | None = None,
    update_existing: bool = False,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> str:
    """Send ``mas_file`` to the management API; return a one-line summary."""
    return register_mas_with_id(
        mgmt_url, mas_file, workspace_id, update_existing, timeout=timeout
    ).summary


def register_mas_with_id(
    mgmt_url: str,
    mas_file: str | Path,
    workspace_id: str | None = None,
    update_existing: bool = False,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> MasRegistration:
    """Send ``mas_file`` to the management API; return the summary and the MAS id.

    The MAS id is the application id the Cognition Fabric knows the app by; it is ``None``
    only when the API's reply carries no id.
    """
    path = Path(mas_file)
    if not path.is_file():
        raise MasRegistrationError(f"MAS file {path} not found")
    raw = path.read_bytes()
    try:
        declaration = json.loads(raw)
    except ValueError:
        raise MasRegistrationError(f"MAS file {path} is not valid JSON") from None
    name = declaration.get("name") if isinstance(declaration, dict) else None
    if not name:
        raise MasRegistrationError(f"MAS file {path} has no name")

    base_url = mgmt_url.rstrip("/")
    workspace = workspace_id
    if not workspace:
        status, payload = _call("GET", f"{base_url}/api/workspaces", None, timeout)
        workspaces = payload.get("workspaces") if isinstance(payload, dict) else None
        if status >= 300 or not workspaces:
            raise MasRegistrationError(
                f"no workspace found at {base_url}/api/workspaces (HTTP {status}); "
                "set observability.workspace_id"
            )
        workspace = str(workspaces[0]["id"])

    collection = f"{base_url}/api/workspaces/{workspace}/multi-agentic-systems"
    status, payload = _call("POST", collection, raw, timeout)
    if status < 300:
        created = payload.get("id") if isinstance(payload, dict) else None
        return MasRegistration(
            f"created MAS '{name}' (id {created or '?'}) in workspace {workspace}",
            str(created) if created else None,
        )
    if status != 409:
        raise MasRegistrationError(
            f"creating the MAS failed with HTTP {status}: {_detail(payload)}"
        )
    if not update_existing:
        raise MasRegistrationError(
            f"a MAS named '{name}' already exists in workspace {workspace}; "
            "set observability.update_existing to update it"
        )

    status, payload = _call("GET", collection, None, timeout)
    systems = payload.get("systems") if isinstance(payload, dict) else None
    found = [s["id"] for s in systems or [] if s.get("name") == name]
    if status >= 300 or not found:
        raise MasRegistrationError(
            f"no MAS named '{name}' found in workspace {workspace} (HTTP {status})"
        )
    status, payload = _call("PUT", f"{collection}/{found[0]}", raw, timeout)
    if status >= 300:
        raise MasRegistrationError(
            f"updating MAS {found[0]} failed with HTTP {status}: {_detail(payload)}"
        )
    return MasRegistration(
        f"updated MAS '{name}' (id {found[0]}) in workspace {workspace}", str(found[0])
    )
