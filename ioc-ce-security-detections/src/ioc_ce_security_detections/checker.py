"""Periodic OXP API health check: ``GET <base_url>/healthz`` through the ``oxp-client`` library."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import httpx
from oxp_client import Client
from oxp_client.api.health import health_check_healthz_get

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.metrics import Metrics
from ioc_ce_security_detections.state import CheckResult, HealthState

logger = logging.getLogger(__name__)

Sleep = Callable[[float], Awaitable[None]]


class OxpChecker:
    """Runs checks sequentially, so they can never overlap, and owns the OXP client."""

    def __init__(
        self,
        settings: Settings,
        state: HealthState,
        *,
        metrics: Metrics | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._settings = settings
        self._state = state
        self._metrics = metrics
        self._sleep = sleep
        self._task: asyncio.Task[None] | None = None
        self._timeout = settings.check_timeout_seconds
        self.verify_tls = settings.oxp_verify_tls
        self.client = Client(
            base_url=settings.oxp_api_base_url.rstrip("/"),
            timeout=httpx.Timeout(self._timeout),
            verify_ssl=self.verify_tls,
            follow_redirects=False,
            raise_on_unexpected_status=False,
            httpx_args={"transport": transport} if transport is not None else {},
        )

    async def run_once(self) -> CheckResult:
        """Perform one check, record it, and return it. Never raises on check failure."""
        started = time.monotonic()
        success = False
        reason: str | None = None
        try:
            # httpx timeouts are per phase; this enforces a total deadline.
            async with asyncio.timeout(self._timeout):
                response = await health_check_healthz_get.asyncio_detailed(client=self.client)
                success = response.status_code == 200
                if not success:
                    reason = f"HTTP {response.status_code}"
        except (TimeoutError, httpx.TimeoutException):
            reason = f"timeout after {self._timeout:g}s"
        except httpx.HTTPError as exc:
            # Class name only: exception messages may echo URLs or other input.
            reason = f"connection error: {type(exc).__name__}"
        except Exception as exc:
            reason = f"unexpected error: {type(exc).__name__}"

        result = CheckResult(
            checked_at=datetime.now(UTC),
            success=success,
            duration_seconds=time.monotonic() - started,
            reason=reason,
        )
        self._state.update(result)
        if self._metrics is not None:
            self._metrics.record(result)
        if success:
            logger.debug("OXP check succeeded in %.3fs", result.duration_seconds)
        else:
            logger.warning("OXP check failed: %s (%.3fs)", reason, result.duration_seconds)
        return result

    async def run_forever(self) -> None:
        while True:
            try:
                await self.run_once()
            except Exception:
                logger.exception("Unexpected error in OXP check cycle")
            await self._sleep(self._settings.check_interval_seconds)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self.run_forever(), name="oxp-checker")

    async def stop(self) -> None:
        """Cancel any running check and release the HTTP client."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        await self.aclose()

    async def aclose(self) -> None:
        await self.client.get_async_httpx_client().aclose()
