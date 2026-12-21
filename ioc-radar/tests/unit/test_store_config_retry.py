#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The background retry after an unreachable start (R4): publish an absent ``default``, never
apply a stored one live."""

import logging

import httpx

from ioc_radar.config import Settings
from ioc_radar.store import item_namespace
from ioc_radar.store_config import ServerConfig, retry_default
from tests.fake_scope import FakeScope

CE_ID = "bbb8abd7-982b-4d07-908d-bc0204930d30"
NS = item_namespace("config")


def startup(**overrides) -> Settings:
    return Settings(
        _env_file=None,
        scope_api_base_url="http://scope.test:8000",
        cfn_retry_interval_seconds=1,
        cfn_retry_max_attempts=3,
        **overrides,
    )


class Clock:
    def __init__(self, on_sleep=None):
        self.sleeps: list[float] = []
        self.on_sleep = on_sleep

    async def __call__(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        if self.on_sleep:
            self.on_sleep(len(self.sleeps))


async def test_an_absent_default_is_published_once_the_store_answers():
    scope = FakeScope()
    scope.fail_store = httpx.Response(500)
    clock = Clock(lambda n: setattr(scope, "fail_store", None) if n == 2 else None)
    done = await retry_default(
        startup(), lambda: CE_ID, transport=httpx.MockTransport(scope), sleep=clock
    )
    assert done
    assert len(clock.sleeps) == 2
    assert [i["key"] for i in scope.stored if i["namespace"] == NS] == ["default"]


async def test_a_stored_default_is_not_applied_live_and_is_logged(caplog):
    scope = FakeScope()
    settings = startup(check_interval_seconds=30)
    stored = dict(
        ServerConfig.from_settings(settings).model_dump(),
        check_interval_seconds=3,
        enforcement={"block_verdicts": ["malicious"]},
    )
    scope.stored.append(
        {
            "ce_id": CE_ID,
            "namespace": NS,
            "key": "default",
            "value": stored,
            "timestamp": "2026-01-01T00:00:00Z",
        }
    )
    with caplog.at_level(logging.INFO):
        done = await retry_default(
            settings, lambda: CE_ID, transport=httpx.MockTransport(scope), sleep=Clock()
        )
    assert done
    assert not scope.writes
    assert "next start" in caplog.text
    assert "=3" not in caplog.text  # no stored value is logged


async def test_it_waits_for_a_ce_id_and_gives_up_after_the_bounded_attempts():
    scope = FakeScope()
    clock = Clock()
    done = await retry_default(
        startup(), lambda: None, transport=httpx.MockTransport(scope), sleep=clock
    )
    assert not done
    assert len(clock.sleeps) == 3
    assert scope.store_reads == 0


async def test_zero_attempts_means_no_retry():
    scope = FakeScope()
    settings = startup()
    settings = settings.model_copy(update={"cfn_retry_max_attempts": 0})
    clock = Clock()
    assert not await retry_default(
        settings, lambda: CE_ID, transport=httpx.MockTransport(scope), sleep=clock
    )
    assert clock.sleeps == []


async def test_the_app_starts_the_retry_only_when_asked():
    import asyncio

    from ioc_radar.main import create_app

    async def yield_sleep(_seconds: float) -> None:
        await asyncio.sleep(0)

    for asked, expected in ((True, ["default"]), (False, [])):
        scope = FakeScope()
        app = create_app(
            startup(),
            run_checker=False,
            transport=httpx.MockTransport(scope),
            sleep=yield_sleep,
            config_retry=asked,
        )
        app.state.ce_identity = type("Identity", (), {"ce_id": CE_ID})()
        async with app.router.lifespan_context(app):
            for _ in range(20):
                await asyncio.sleep(0.01)
        assert [i["key"] for i in scope.stored if i["namespace"] == NS] == expected
