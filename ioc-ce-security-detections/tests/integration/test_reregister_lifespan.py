#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio
import time

import httpx
from fastapi.testclient import TestClient

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.main import create_app
from ioc_ce_security_detections.registration import CeIdentity
from tests.fake_cfn import CE_ID, CFN_ID, FakeCfn, created


def make_settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "oxp_api_base_url": "http://oxp.test:8000",
        "cfn_url": "http://cfn.test:9002",
        "cfn_retry_interval_seconds": 0.05,
        "cfn_retry_max_attempts": 5,
        "cfn_timeout_seconds": 1,
    } | overrides
    return Settings(**values)


def wait_for(predicate, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_loop_adopts_the_identity_while_endpoints_keep_answering():
    cfn = FakeCfn(post=[httpx.ConnectError("down"), created()])
    app = create_app(make_settings(), run_checker=False, cfn_transport=cfn.transport)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert wait_for(lambda: app.state.ce_identity is not None)
        assert client.get("/health").status_code == 200
        assert app.state.ce_identity == CeIdentity(ce_id=CE_ID, cfn_id=CFN_ID)
        # the next cognition store write uses the new id
        assert app.state.ce_id_provider() == CE_ID
    assert cfn.calls("POST") == 2


def test_no_loop_when_the_first_attempt_succeeded():
    cfn = FakeCfn(post=[created()])
    identity = CeIdentity(ce_id=CE_ID, cfn_id=CFN_ID)
    app = create_app(
        make_settings(), run_checker=False, cfn_transport=cfn.transport, ce_identity=identity
    )
    with TestClient(app):
        time.sleep(0.2)
    assert cfn.requests == []


def test_no_loop_without_a_cfn_url_or_with_zero_attempts():
    cfn = FakeCfn(post=[created()])
    for overrides in ({"cfn_url": None}, {"cfn_retry_max_attempts": 0}):
        app = create_app(
            make_settings(**overrides), run_checker=False, cfn_transport=cfn.transport
        )
        with TestClient(app):
            time.sleep(0.2)
    assert cfn.requests == []


def test_shutdown_cancels_a_hanging_attempt_promptly():
    async def hang(request):
        await asyncio.sleep(3600)

    cfn = FakeCfn(handler=hang)
    app = create_app(
        make_settings(cfn_timeout_seconds=30), run_checker=False, cfn_transport=cfn.transport
    )
    started = time.monotonic()
    with TestClient(app):
        assert wait_for(lambda: len(cfn.requests) == 1)
    assert time.monotonic() - started < 3
