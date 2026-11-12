#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio
import logging
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from ioc_ce_security_detections import main
from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.main import create_app
from ioc_ce_security_detections.registration import CeIdentity, register_ce
from tests.conftest import SCHEMA_PATH
from tests.fake_cfn import CE_ID, CFN_ID, FakeCfn

IDENTITY = CeIdentity(ce_id=CE_ID, cfn_id=CFN_ID)


@pytest.fixture
def run_env(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)  # no stray .env
    monkeypatch.setenv("IOCCE_OXP_API_BASE_URL", "http://oxp.test:8000")
    monkeypatch.setenv("IOCCE_EVENT_SCHEMA_PATH", str(SCHEMA_PATH))
    return monkeypatch


class RunProbe:
    def __init__(self, monkeypatch, result):
        self.events: list[str] = []
        self.app = None
        self.run_kwargs: dict = {}
        real_create = main.create_app

        async def fake_register(settings, **kwargs):
            self.events.append("register")
            return result

        def spy_create(*args, **kwargs):
            self.events.append("create_app")
            self.app = real_create(*args, **kwargs)
            return self.app

        def fake_uvicorn(app, **kwargs):
            self.events.append("uvicorn")

        monkeypatch.setattr(main, "register_ce", fake_register)
        monkeypatch.setattr(main, "create_app", spy_create)
        monkeypatch.setattr(main.uvicorn, "run", fake_uvicorn)


def test_run_registers_once_before_the_app_is_created(run_env):
    run_env.setenv("IOCCE_CFN_URL", "http://cfn.test:9002")
    probe = RunProbe(run_env, IDENTITY)
    main.run()
    assert probe.events == ["register", "create_app", "uvicorn"]
    assert probe.app.state.ce_identity == IDENTITY


def test_identity_survives_the_conflict_path(run_env):
    # register_ce returns the same type for 201 and for 409 -> PATCH; run() only forwards it.
    run_env.setenv("IOCCE_CFN_URL", "http://cfn.test:9002")
    probe = RunProbe(run_env, CeIdentity(ce_id=CE_ID, cfn_id="cfn-after-patch"))
    main.run()
    assert probe.app.state.ce_identity.cfn_id == "cfn-after-patch"


def test_without_a_cfn_url_there_is_no_request_and_a_log_line(run_env, caplog):
    probe = RunProbe(run_env, IDENTITY)
    with caplog.at_level(logging.INFO):
        main.run()
    assert "register" not in probe.events
    assert probe.app.state.ce_identity is None
    assert "unregistered" in caplog.text


def test_failed_registration_still_builds_the_app(run_env):
    run_env.setenv("IOCCE_CFN_URL", "http://cfn.test:9002")
    probe = RunProbe(run_env, None)
    main.run()
    assert probe.events == ["register", "create_app", "uvicorn"]
    assert probe.app.state.ce_identity is None


def serves(app) -> None:
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/metrics").status_code == 200


@pytest.mark.parametrize(
    "reply",
    [httpx.Response(503), httpx.ConnectError("refused"), "hang"],
)
async def test_unreachable_refusing_or_hanging_cfn_leaves_the_app_serving(reply):
    if reply == "hang":

        async def hang(request):
            await asyncio.sleep(5)

        cfn = FakeCfn(handler=hang)
    else:
        cfn = FakeCfn(post=[reply])
    settings = Settings(
        _env_file=None,
        oxp_api_base_url="http://oxp.test:8000",
        cfn_url="http://cfn.test:9002",
        cfn_timeout_seconds=0.1,
    )
    started = asyncio.get_running_loop().time()
    identity = await register_ce(settings, transport=cfn.transport)
    assert identity is None
    assert asyncio.get_running_loop().time() - started < 2
    await asyncio.to_thread(
        serves, create_app(settings, run_checker=False, ce_identity=identity)
    )


def test_create_app_with_defaults_never_contacts_cfn():
    cfn = FakeCfn(post=[httpx.Response(201)])
    settings = Settings(
        _env_file=None, oxp_api_base_url="http://oxp.test:8000", cfn_url="http://cfn.test:9002"
    )
    serves(create_app(settings, run_checker=False, cfn_transport=cfn.transport))
    assert cfn.requests == []
