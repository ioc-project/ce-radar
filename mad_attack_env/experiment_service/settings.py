#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Settings and readiness of the experiment HTTP service (environment only)."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

_PACKAGE_ROOT = Path(__file__).resolve().parent.parent
_MIB = 1024 * 1024


def _int(env: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    raw = env.get(name, "")
    if raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be an integer") from None
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


@dataclass(frozen=True)
class Settings:
    """Service settings; every value comes from the environment."""

    token: str
    host: str
    port: int
    state_dir: Path
    output_dir: Path
    stack_dir: Path
    history: int
    artifact_max_bytes: int
    cancel_sigint_wait: float
    cancel_sigterm_wait: float
    child_command: tuple[str, ...]
    gateway_key: bool
    gateway_url: bool

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        return cls(
            token=env.get("EXPERIMENT_SERVICE_TOKEN", ""),
            host=env.get("EXPERIMENT_SERVICE_HOST", "0.0.0.0"),
            port=_int(env, "EXPERIMENT_SERVICE_PORT", 8000, 1, 65535),
            state_dir=Path(env.get("EXPERIMENT_SERVICE_STATE_DIR", "/tmp/experiment-service")),
            output_dir=Path(env.get("EXPERIMENT_OUTPUT_DIR", str(_PACKAGE_ROOT / "output"))),
            stack_dir=Path(env.get("EXPERIMENT_SERVICE_STACK_DIR", "/stack/deploy/mad_attack_env")),
            history=_int(env, "EXPERIMENT_SERVICE_HISTORY", 20, 1, 1000),
            artifact_max_bytes=_int(env, "EXPERIMENT_ARTIFACT_MAX_MIB", 512, 1, 1_000_000) * _MIB,
            cancel_sigint_wait=float(env.get("EXPERIMENT_CANCEL_SIGINT_WAIT", "10")),
            cancel_sigterm_wait=float(env.get("EXPERIMENT_CANCEL_SIGTERM_WAIT", "5")),
            child_command=(sys.executable, "-m", "runners.cli"),
            gateway_key=bool(env.get("OPENAI_API_KEY")),
            gateway_url=bool(env.get("OPENAI_BASE_URL")),
        )

    def with_child_command(self, command: tuple[str, ...]) -> Settings:
        """Return a copy that starts ``command`` instead of the CLI (tests)."""
        return Settings(**{**self.__dict__, "child_command": command})


def _writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    return path.is_dir() and os.access(path, os.W_OK)


def readiness(settings: Settings, experiment_count: int) -> tuple[bool, str | None]:
    """Return ``(ready, reason)``; the reason names missing items, never their values."""
    missing: list[str] = []
    if not settings.token:
        missing.append("EXPERIMENT_SERVICE_TOKEN is not set")
    if not settings.gateway_key:
        missing.append("OPENAI_API_KEY is not set")
    if not settings.gateway_url:
        missing.append("OPENAI_BASE_URL is not set")
    if not _writable_dir(settings.state_dir):
        missing.append("the state directory is not writable")
    if not _writable_dir(settings.output_dir):
        missing.append("the output directory is not writable")
    if experiment_count < 1:
        missing.append("no experiments are available")
    return (not missing, "; ".join(missing) or None)
