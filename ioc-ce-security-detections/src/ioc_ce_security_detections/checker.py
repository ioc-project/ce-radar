"""Periodic OXP API health check: one HTTP GET to ``<base_url>/healthz``."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import httpx

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.metrics import Metrics
from ioc_ce_security_detections.state import CheckResult, HealthState

logger = logging.getLogger(__name__)

Sleep = Callable[[float], Awaitable[None]]


class OxpChecker:
    """Runs checks sequentially, so they can never overlap, and owns the HTTP client."""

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
        self._url = settings.oxp_api_base_url.rstrip("/") + "/healthz"
        self._timeout = settings.check_timeout_seconds
        self.verify_tls = settings.oxp_verify_tls
        self.client = httpx.AsyncClient(
            transport=transport,
            verify=self.verify_tls,
            follow_redirects=False,
            timeout=httpx.Timeout(self._timeout),
        )

    async def run_once(self) -> CheckResult:
        """Perform one check, record it, and return it. Never raises on check failure."""
        started = time.monotonic()
        success = False
        reason: str | None = None
        try:
            # httpx timeouts are per phase; this enforces a total deadline.
            async with asyncio.timeout(self._timeout):
                async with self.client.stream("GET", self._url) as response:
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
        await self.client.aclose()
