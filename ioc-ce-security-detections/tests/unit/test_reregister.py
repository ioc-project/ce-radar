#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio
import logging

import httpx
import pytest
from fastapi import FastAPI

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.registration import CeIdentity, reregister_loop
from tests.fake_cfn import CE_ID, CFN_ID, FakeCfn, created

DOWN = httpx.ConnectError("down")
SECRET = "s3cr3t-token"


def make_settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "oxp_api_base_url": "http://oxp.test:8000",
        "cfn_url": "http://cfn.test:9002",
        "cfn_retry_interval_seconds": 30,
        "cfn_retry_max_attempts": 3,
        "cfn_timeout_seconds": 1,
    } | overrides
    return Settings(**values)


def make_app() -> FastAPI:
    app = FastAPI()
    app.state.ce_identity = None
    return app


class Sleeps:
    def __init__(self):
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)
        await asyncio.sleep(0)


async def test_retries_every_interval_until_success():
    app, sleeps = make_app(), Sleeps()
    cfn = FakeCfn(post=[DOWN, DOWN, created()])
    await reregister_loop(app, make_settings(), transport=cfn.transport, sleep=sleeps)
    assert app.state.ce_identity == CeIdentity(ce_id=CE_ID, cfn_id=CFN_ID)
    assert cfn.calls("POST") == 3
    assert sleeps.delays == [30, 30, 30]  # one wait before every attempt


async def test_stops_after_the_first_success():
    app, sleeps = make_app(), Sleeps()
    cfn = FakeCfn(post=[created()])
    await reregister_loop(app, make_settings(), transport=cfn.transport, sleep=sleeps)
    assert cfn.calls("POST") == 1


async def test_gives_up_after_the_maximum_and_logs_one_error(caplog):
    app, sleeps = make_app(), Sleeps()
    cfn = FakeCfn(post=[httpx.Response(500, text=SECRET)])
    with caplog.at_level(logging.DEBUG):
        await reregister_loop(
            app, make_settings(cfn_retry_max_attempts=2), transport=cfn.transport, sleep=sleeps
        )
    assert cfn.calls("POST") == 2
    assert app.state.ce_identity is None
    errors = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert len(errors) == 1
    assert SECRET not in caplog.text


async def test_zero_attempts_does_nothing():
    app, sleeps = make_app(), Sleeps()
    cfn = FakeCfn(post=[created()])
    await reregister_loop(
        app, make_settings(cfn_retry_max_attempts=0), transport=cfn.transport, sleep=sleeps
    )
    assert cfn.requests == [] and sleeps.delays == []


async def test_no_loop_without_a_cfn_url():
    app, sleeps = make_app(), Sleeps()
    cfn = FakeCfn(post=[created()])
    await reregister_loop(app, make_settings(cfn_url=None), transport=cfn.transport, sleep=sleeps)
    assert cfn.requests == []


async def test_cancelled_promptly_while_sleeping():
    app = make_app()
    cfn = FakeCfn(post=[created()])

    async def forever(seconds: float) -> None:
        await asyncio.sleep(3600)

    task = asyncio.create_task(
        reregister_loop(app, make_settings(), transport=cfn.transport, sleep=forever)
    )
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 1)
    assert cfn.requests == []


async def test_cancelled_promptly_mid_request():
    app = make_app()

    async def hang(request):
        await asyncio.sleep(3600)

    cfn = FakeCfn(handler=hang)
    task = asyncio.create_task(
        reregister_loop(app, make_settings(), transport=cfn.transport, sleep=Sleeps())
    )
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 1)
