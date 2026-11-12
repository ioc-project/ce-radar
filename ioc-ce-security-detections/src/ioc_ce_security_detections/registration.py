#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Registration of this CE with the Cognition Fabric (CFN).

``register_ce`` runs once before the app starts; ``reregister_loop`` keeps trying in the
background, a bounded number of times, when that first attempt failed. Failure reasons are
status codes or class names only: request and response bodies are never logged.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import FastAPI

from ioc_ce_security_detections.config import CE_TYPE, Settings

logger = logging.getLogger(__name__)

CE_ENDPOINT = "ioc.ce.v1.CognitionEngine"
HEALTH_PATH = "/health"
REGISTRATION_PATH = "/api/cognition-engine"

Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class CeIdentity:
    """The identifiers CFN issued for this CE."""

    ce_id: str
    cfn_id: str


class _Failed(Exception):
    """A failed attempt; the message is a short reason that contains no response content."""


def _address_fields(settings: Settings) -> dict[str, str]:
    return {
        "enforcing_url": f"{settings.ce_host}:{settings.grpc_port}",
        "enforcing_endpoint": CE_ENDPOINT,
        "health_url": f"http://{settings.ce_host}:{settings.port}",
        "health_endpoint": HEALTH_PATH,
    }


def _registration_payload(settings: Settings) -> dict[str, str]:
    payload = {
        "name": settings.ce_name,
        "version": settings.ce_version,
        "ce_type": CE_TYPE,
        **_address_fields(settings),
    }
    if settings.enable_notifications:
        payload["notification_url"] = f"http://{settings.ce_host}:{settings.port}"
        payload["notification_endpoint"] = settings.notification_path
    return payload


def _identity(response: httpx.Response, *id_keys: str) -> CeIdentity:
    try:
        data = response.json()
    except ValueError:
        raise _Failed("response is not JSON") from None
    if not isinstance(data, dict):
        raise _Failed("response is not a JSON object")
    ce_id = next((data[k] for k in id_keys if isinstance(data.get(k), str) and data[k]), None)
    cfn_id = data.get("cfn_id")
    if ce_id is None or not isinstance(cfn_id, str) or not cfn_id:
        raise _Failed("response lacks the CE or CFN id")
    return CeIdentity(ce_id=ce_id, cfn_id=cfn_id)


def _existing_id(response: httpx.Response) -> str:
    try:
        data: Any = response.json()
    except ValueError:
        data = None
    candidates = []
    if isinstance(data, dict):
        detail = data.get("detail")
        nested = detail.get("existing_ce_id") if isinstance(detail, dict) else None
        candidates = [data.get("existing_ce_id"), nested]
    existing = next((c for c in candidates if isinstance(c, str) and c), None)
    if existing is None:
        raise _Failed("conflict response has no existing_ce_id")
    return existing


async def _attempt(client: httpx.AsyncClient, settings: Settings) -> CeIdentity:
    base = settings.cfn_url or ""
    response = await client.post(base + REGISTRATION_PATH, json=_registration_payload(settings))
    if response.status_code == 201:
        return _identity(response, "ce_id", "id")
    if response.status_code != 409:
        raise _Failed(f"HTTP {response.status_code}")
    # The (name, version) pair is known: the address may have changed since the last start.
    existing = _existing_id(response)
    logger.info("CE already registered, updating its addresses")
    patched = await client.patch(
        f"{base}{REGISTRATION_PATH}/{quote(existing, safe='')}", json=_address_fields(settings)
    )
    if patched.status_code != 200:
        raise _Failed(f"update failed: HTTP {patched.status_code}")
    return _identity(patched, "id", "ce_id")


async def register_ce(
    settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None
) -> CeIdentity | None:
    """Register (POST, or PATCH on a 409). One deadline covers the whole attempt; never raises."""
    if settings.cfn_url is None:
        return None
    try:
        async with asyncio.timeout(settings.cfn_timeout_seconds):
            async with httpx.AsyncClient(
                transport=transport, follow_redirects=False, timeout=settings.cfn_timeout_seconds
            ) as client:
                identity = await _attempt(client, settings)
    except _Failed as exc:
        logger.warning("CE registration failed: %s", exc)
        return None
    except TimeoutError:
        logger.warning("CE registration failed: timeout after %gs", settings.cfn_timeout_seconds)
        return None
    except httpx.HTTPError as exc:
        logger.warning("CE registration failed: connection error: %s", type(exc).__name__)
        return None
    except Exception as exc:
        logger.warning("CE registration failed: unexpected error: %s", type(exc).__name__)
        return None
    logger.info("CE registered: ce_id=%s cfn_id=%s", identity.ce_id, identity.cfn_id)
    return identity


async def reregister_loop(
    app: FastAPI,
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    sleep: Sleep = asyncio.sleep,
) -> None:
    """Retry in the background after a failed first attempt, then stop (success or exhausted)."""
    if settings.cfn_url is None:
        return
    for _ in range(settings.cfn_retry_max_attempts):
        await sleep(settings.cfn_retry_interval_seconds)
        identity = await register_ce(settings, transport=transport)
        if identity is not None:
            app.state.ce_identity = identity
            return
    if settings.cfn_retry_max_attempts:
        logger.error(
            "CE registration abandoned after %d background attempts; cognition store output "
            "stays off until the CE is restarted",
            settings.cfn_retry_max_attempts,
        )
