#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Tunables kept in the cognition store (``ioc.ce.radar.config``).

``default`` holds the server-wide tunables and, once stored, takes priority over the
environment; one item per MAS id holds the per-application tunables. Both also hold the blocking
rule ``enforcement`` shared with the detection UI (contract:
frontend/spec/radar-config.schema.yaml): RADAR writes it only where it is absent and never acts on
it. Only the fields named here can be stored, so a credential, URL or any event content never
reaches the store. Failure reasons are status codes or class names; stored values are never logged.
"""

from __future__ import annotations

import asyncio
import copy
import logging
import math
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, get_type_hints

import httpx
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from ioc_radar import config as _config
from ioc_radar.config import Settings
from ioc_radar.scope_api import ScopeApi
from ioc_radar.store import build_config_item, read_config_item, write_item

logger = logging.getLogger(__name__)

Sleep = Callable[[float], Awaitable[None]]

DEFAULT_KEY = "default"

# The constraints are those of Settings (shared annotated types in ioc_radar.config).
SERVER_FIELDS = (
    "check_interval_seconds",
    "check_timeout_seconds",
    "max_events_per_session",
    "max_ended_sessions",
    "events_page_size",
    "event_index_delay_seconds",
    "running_session_max_age_seconds",
    "always_block_agents",
    "mas_id_cache_size",
    "state_cache_max_mib",
)
APPLICATION_FIELDS = SERVER_FIELDS[:8]

# The blocking rule: written by RADAR where it is absent, owned by the detection UI afterwards.
ENFORCEMENT_FIELD = "enforcement"
DEFAULT_ENFORCEMENT: dict[str, list[str]] = {"block_verdicts": ["malicious"]}


class ServerConfig(BaseModel):
    """The ``default`` item: the server-wide tunables."""

    model_config = ConfigDict(extra="ignore")

    check_interval_seconds: _config.CheckIntervalSeconds
    check_timeout_seconds: _config.CheckTimeoutSeconds
    max_events_per_session: _config.MaxEventsPerSession
    max_ended_sessions: _config.MaxEndedSessions
    events_page_size: _config.EventsPageSize
    event_index_delay_seconds: _config.EventIndexDelaySeconds
    running_session_max_age_seconds: _config.RunningSessionMaxAgeSeconds
    always_block_agents: _config.AgentIdList
    mas_id_cache_size: _config.MasIdCacheSize
    state_cache_max_mib: _config.StateCacheMaxMib

    @classmethod
    def from_settings(cls, settings: Settings) -> ServerConfig:
        return cls(**{name: getattr(settings, name) for name in SERVER_FIELDS})


class ApplicationConfig(BaseModel):
    """A per-application item (key = MAS id): the tunables that can differ per application."""

    model_config = ConfigDict(extra="ignore")

    check_interval_seconds: _config.CheckIntervalSeconds
    check_timeout_seconds: _config.CheckTimeoutSeconds
    max_events_per_session: _config.MaxEventsPerSession
    max_ended_sessions: _config.MaxEndedSessions
    events_page_size: _config.EventsPageSize
    event_index_delay_seconds: _config.EventIndexDelaySeconds
    running_session_max_age_seconds: _config.RunningSessionMaxAgeSeconds
    always_block_agents: _config.AgentIdList

    @classmethod
    def from_settings(cls, settings: Settings) -> ApplicationConfig:
        return cls(**{name: getattr(settings, name) for name in APPLICATION_FIELDS})

    @classmethod
    def from_values(cls, values: Mapping[str, Any]) -> ApplicationConfig:
        return cls(**{name: values[name] for name in APPLICATION_FIELDS})


_ADAPTERS = {
    name: TypeAdapter(hint)
    for name, hint in get_type_hints(ServerConfig, include_extras=True).items()
    if name in SERVER_FIELDS
}


@dataclass(frozen=True)
class Stored:
    """What a stored item holds. ``well_formed`` is False when it is not a JSON object."""

    well_formed: bool
    valid: dict[str, Any]
    invalid: tuple[str, ...] = ()  # present but unusable, by field name only
    missing: tuple[str, ...] = ()


def parse_stored(value: Any, fields: tuple[str, ...]) -> Stored:
    """Sort the stored ``fields`` into usable, unusable and absent; other keys are ignored.

    Each field is checked on its own with the constraint of its setting, strictly: a string, a
    boolean or NaN is not a number here, so one bad value never costs the others.
    """
    if not isinstance(value, dict):
        return Stored(False, {}, (), ())
    valid: dict[str, Any] = {}
    invalid: list[str] = []
    missing: list[str] = []
    for name in fields:
        if name not in value:
            missing.append(name)
            continue
        raw = value[name]
        try:
            checked = _ADAPTERS[name].validate_python(raw, strict=True)
        except ValidationError:
            invalid.append(name)
            continue
        if isinstance(checked, float) and not math.isfinite(checked):
            invalid.append(name)
            continue
        valid[name] = checked
    return Stored(True, valid, tuple(invalid), tuple(missing))


class _Enforcement(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    block_verdicts: list[Literal["suspicious", "malicious"]]


def parse_enforcement(value: Any) -> tuple[str, dict[str, Any] | None]:
    """The blocking rule of a stored item: ``("absent", None)``, ``("valid", rule)`` or
    ``("invalid", None)``. Valid is an object with only ``block_verdicts``, distinct verdicts
    among ``suspicious`` and ``malicious`` (``[]`` blocks nothing)."""
    if not isinstance(value, dict) or ENFORCEMENT_FIELD not in value:
        return "absent", None
    rule = value[ENFORCEMENT_FIELD]
    try:
        verdicts = _Enforcement.model_validate(rule).block_verdicts
    except ValidationError:
        return "invalid", None
    if len(set(verdicts)) != len(verdicts):
        return "invalid", None
    return "valid", rule


@dataclass(frozen=True)
class DefaultPlan:
    """What start-up does with the ``default`` item.

    ``effective`` are the settings to run with; ``write`` is the body to store (None: leave the
    item as it is); ``applied`` names the stored fields that took effect; ``invalid`` names the
    unusable ones (never their values).
    """

    effective: Settings
    write: dict[str, Any] | None
    well_formed: bool = True
    applied: tuple[str, ...] = ()
    invalid: tuple[str, ...] = ()


def plan_default(settings: Settings, *, found: bool, value: Any) -> DefaultPlan:
    """Pure decision: stored valid values win over ``settings``; an absent item is written; an
    item with only missing fields (the blocking rule included) is completed; an item with anything
    unusable is never rewritten (the operator's content is not silently replaced). A stored
    blocking rule is never changed; an absent one is written as ``DEFAULT_ENFORCEMENT``."""
    if not found:
        return DefaultPlan(
            settings,
            {
                **ServerConfig.from_settings(settings).model_dump(),
                ENFORCEMENT_FIELD: copy.deepcopy(DEFAULT_ENFORCEMENT),
            },
        )
    stored = parse_stored(value, SERVER_FIELDS)
    if not stored.well_formed:
        return DefaultPlan(settings, None, well_formed=False)
    effective = settings.model_copy(update=stored.valid)
    rule_state, _ = parse_enforcement(value)
    invalid = stored.invalid + ((ENFORCEMENT_FIELD,) if rule_state == "invalid" else ())
    write = None
    if (stored.missing or rule_state == "absent") and not invalid:
        fill = ServerConfig.from_settings(effective).model_dump()
        write = {**value, **{name: fill[name] for name in stored.missing}}
        if rule_state == "absent":
            write[ENFORCEMENT_FIELD] = copy.deepcopy(DEFAULT_ENFORCEMENT)
    return DefaultPlan(effective, write, True, tuple(stored.valid), invalid)


@dataclass(frozen=True)
class LoadResult:
    """``status``: ``published`` (written), ``completed`` (missing fields filled), ``stored``
    (read as is), ``invalid`` (not usable as a whole) or ``unreachable`` (``reason`` says why:
    a status code or class name only)."""

    settings: Settings
    status: str
    reason: str | None = None
    applied: tuple[str, ...] = ()


async def load_default(client: ScopeApi, settings: Settings, ce_id: str) -> LoadResult:
    """Read ``default`` and combine it with ``settings`` (see ``plan_default``); write it when the
    plan says so. Never raises on a store failure: the startup settings are then returned."""
    read = await read_config_item(client, settings, ce_id, DEFAULT_KEY)
    if read.reason is not None:
        return LoadResult(settings, "unreachable", read.reason)
    plan = plan_default(settings, found=read.found, value=read.value)
    if not plan.well_formed:
        logger.warning(
            "Stored configuration %r is not an object; using the startup values", DEFAULT_KEY
        )
        return LoadResult(settings, "invalid")
    if plan.invalid:
        logger.warning(
            "Stored configuration %r: unusable values for %s; the item is left as stored and an "
            "unusable tunable takes its startup value",
            DEFAULT_KEY,
            ", ".join(plan.invalid),
        )
    status = "stored"
    if plan.write is not None:
        reason = await write_item(
            client, settings, build_config_item(ce_id, DEFAULT_KEY, plan.write)
        )
        if reason is not None:
            logger.warning("Stored configuration %r not written: %s", DEFAULT_KEY, reason)
            return LoadResult(plan.effective, "unreachable", reason, plan.applied)
        status = "published" if not read.found else "completed"
    return LoadResult(plan.effective, status, None, plan.applied)


async def resolve_startup_settings(
    settings: Settings,
    ce_id: str | None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> LoadResult:
    """The settings to run with: ``settings`` with the stored ``default`` applied. One bounded
    attempt with a short-lived client; without a CE id or with the store unreachable the startup
    settings are returned and the caller may retry (``retry_default``)."""
    if ce_id is None:
        return LoadResult(settings, "unreachable", "no CE id")
    client = ScopeApi(
        settings.scope_api_base_url,
        settings.check_timeout_seconds,
        verify_tls=settings.scope_verify_tls,
        transport=transport,
    )
    try:
        return await load_default(client, settings, ce_id)
    finally:
        await client.aclose()


async def retry_default(
    settings: Settings,
    ce_id_provider: Callable[[], str | None],
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    sleep: Sleep = asyncio.sleep,
) -> bool:
    """After an unreachable start: try again every ``cfn_retry_interval_seconds``, at most
    ``cfn_retry_max_attempts`` times. An absent ``default`` is published; one that exists is not
    applied live (components take their values at construction) and the log says it applies at
    the next start. Returns True when the store answered."""
    for _ in range(settings.cfn_retry_max_attempts):
        await sleep(settings.cfn_retry_interval_seconds)
        ce_id = ce_id_provider()
        if ce_id is None:
            continue
        result = await resolve_startup_settings(settings, ce_id, transport=transport)
        if result.status == "unreachable":
            continue
        changed = [n for n in SERVER_FIELDS if getattr(result.settings, n) != getattr(settings, n)]
        if changed:
            logger.info(
                "Stored configuration differs from the running one (%s); it applies at the "
                "next start",
                ", ".join(changed),
            )
        return True
    if settings.cfn_retry_max_attempts:
        logger.warning(
            "Stored configuration not reached after %d background attempts",
            settings.cfn_retry_max_attempts,
        )
    return False


class ApplicationConfigRegistrar:
    """Creates the per-application item the first time a MAS id is seen, never overwriting one.

    The values come from the stored ``default`` read at that moment (each tunable that is not
    usable there is taken from ``settings``, the effective settings; the blocking rule is a copy of
    the stored one, or ``DEFAULT_ENFORCEMENT`` when there is no usable one). The store replaces an
    item on a repeated (namespace, key) and has no conditional write, so the item is read first; one
    lock serialises the calls of this instance. A failure is logged by reason only, nothing is
    remembered, and the next call for the id tries again.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._max = settings.mas_id_cache_size
        self._ensured: OrderedDict[str, None] = OrderedDict()
        self._lock = asyncio.Lock()
        self._warned_reserved = False

    @property
    def remembered(self) -> int:
        return len(self._ensured)

    def _remember(self, mas_id: str) -> None:
        self._ensured[mas_id] = None
        self._ensured.move_to_end(mas_id)
        while len(self._ensured) > self._max:
            self._ensured.popitem(last=False)

    async def ensure(self, client: ScopeApi, ce_id: str, mas_id: str | None) -> bool:
        """True when the item exists after the call; False when skipped or on a failure."""
        if not mas_id:
            return False
        if mas_id == DEFAULT_KEY:
            if not self._warned_reserved:
                self._warned_reserved = True
                logger.warning(
                    "Application id %r is reserved for the server entry; no entry made", DEFAULT_KEY
                )
            return False
        if mas_id in self._ensured:
            self._ensured.move_to_end(mas_id)
            return True
        async with self._lock:
            if mas_id in self._ensured:
                return True
            existing = await read_config_item(client, self._settings, ce_id, mas_id)
            if existing.reason is not None:
                logger.warning("Application configuration not read: reason=%s", existing.reason)
                return False
            if existing.found:
                self._remember(mas_id)
                return True
            reason = await write_item(
                client,
                self._settings,
                build_config_item(ce_id, mas_id, await self._values(client, ce_id), mas_id=mas_id),
            )
            if reason is not None:
                logger.warning("Application configuration not written: reason=%s", reason)
                return False
            self._remember(mas_id)
            logger.info("Application configuration created from %r", DEFAULT_KEY)
            return True

    async def _values(self, client: ScopeApi, ce_id: str) -> dict[str, Any]:
        default = (await read_config_item(client, self._settings, ce_id, DEFAULT_KEY)).value
        stored = parse_stored(default, APPLICATION_FIELDS)
        values = {name: getattr(self._settings, name) for name in APPLICATION_FIELDS}
        values.update(stored.valid)
        rule_state, rule = parse_enforcement(default)
        return {
            **ApplicationConfig.from_values(values).model_dump(),
            ENFORCEMENT_FIELD: rule
            if rule_state == "valid"
            else copy.deepcopy(DEFAULT_ENFORCEMENT),
        }
