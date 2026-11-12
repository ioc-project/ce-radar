#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio
import logging

import httpx
import pytest

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.registration import CeIdentity, register_ce
from tests.fake_cfn import CE_ID, CFN_ID, FakeCfn, conflict, created, updated

SECRET = "s3cr3t-token"


def make_settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "oxp_api_base_url": "http://oxp.test:8000",
        "cfn_url": "http://cfn.test:9002",
        "ce_host": "ce.test",
        "port": 8080,
        "grpc_port": 50051,
        "ce_name": "detect-ce",
        "ce_version": "1.2.3",
        "cfn_timeout_seconds": 1,
    } | overrides
    return Settings(**values)


async def test_created_returns_the_identity():
    cfn = FakeCfn(post=[created()])
    identity = await register_ce(make_settings(), transport=cfn.transport)
    assert identity == CeIdentity(ce_id=CE_ID, cfn_id=CFN_ID)
    assert cfn.calls("POST") == 1 and cfn.calls("PATCH") == 0
    assert str(cfn.requests[0].url) == "http://cfn.test:9002/api/cognition-engine"


async def test_payload_content():
    cfn = FakeCfn(post=[created()])
    await register_ce(make_settings(), transport=cfn.transport)
    (body,) = cfn.bodies("POST")
    assert body == {
        "name": "detect-ce",
        "version": "1.2.3",
        "ce_type": "DETECTIVE",
        "enforcing_url": "ce.test:50051",
        "enforcing_endpoint": "ioc.ce.v1.CognitionEngine",
        "health_url": "http://ce.test:8080",
        "health_endpoint": "/health",
        "notification_url": "http://ce.test:8080",
        "notification_endpoint": "/notification",
    }


async def test_notification_fields_only_when_enabled():
    cfn = FakeCfn(post=[created()])
    await register_ce(make_settings(enable_notifications=False), transport=cfn.transport)
    (body,) = cfn.bodies("POST")
    assert "notification_url" not in body and "notification_endpoint" not in body


async def test_custom_notification_path_is_announced():
    cfn = FakeCfn(post=[created()])
    await register_ce(make_settings(notification_path="/hook"), transport=cfn.transport)
    assert cfn.bodies("POST")[0]["notification_endpoint"] == "/hook"


@pytest.mark.parametrize("nested", [False, True])
async def test_conflict_patches_the_existing_record(nested):
    cfn = FakeCfn(post=[conflict(nested=nested)], patch=[updated(cfn_id="cfn-2")])
    identity = await register_ce(make_settings(), transport=cfn.transport)
    assert identity == CeIdentity(ce_id=CE_ID, cfn_id="cfn-2")
    patch = [r for r in cfn.requests if r.method == "PATCH"][0]
    assert str(patch.url) == f"http://cfn.test:9002/api/cognition-engine/{CE_ID}"
    assert cfn.bodies("PATCH") == [
        {
            "enforcing_url": "ce.test:50051",
            "enforcing_endpoint": "ioc.ce.v1.CognitionEngine",
            "health_url": "http://ce.test:8080",
            "health_endpoint": "/health",
        }
    ]


async def test_existing_id_is_escaped_in_the_path():
    cfn = FakeCfn(post=[conflict("a/b c")], patch=[updated("a/b c")])
    await register_ce(make_settings(), transport=cfn.transport)
    patch = [r for r in cfn.requests if r.method == "PATCH"][0]
    assert patch.url.raw_path == b"/api/cognition-engine/a%2Fb%20c"


async def test_conflict_without_an_id_is_a_failure(caplog):
    cfn = FakeCfn(post=[conflict(None)])
    with caplog.at_level(logging.DEBUG):
        assert await register_ce(make_settings(), transport=cfn.transport) is None
    assert cfn.calls("PATCH") == 0
    assert "existing_ce_id" in caplog.text


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(500, text=f"boom {SECRET}"),
        httpx.Response(422, json={"detail": SECRET}),
        httpx.Response(201, text="not json " + SECRET),
        httpx.Response(201, json={"ce_id": CE_ID}),
        httpx.Response(302, headers={"location": "http://elsewhere.test/"}),
        httpx.ConnectError(SECRET),
    ],
)
async def test_failures_return_none_and_log_no_content(reply, caplog):
    cfn = FakeCfn(post=[reply])
    with caplog.at_level(logging.DEBUG):
        assert await register_ce(make_settings(), transport=cfn.transport) is None
    assert SECRET not in caplog.text
    assert cfn.calls("POST") == 1  # a redirect is not followed


async def test_failed_patch_returns_none(caplog):
    cfn = FakeCfn(post=[conflict()], patch=[httpx.Response(500, text=SECRET)])
    with caplog.at_level(logging.DEBUG):
        assert await register_ce(make_settings(), transport=cfn.transport) is None
    assert SECRET not in caplog.text


async def test_slow_response_fails_within_the_deadline():
    async def hang(request):
        await asyncio.sleep(5)

    cfn = FakeCfn(handler=hang)
    started = asyncio.get_running_loop().time()
    identity = await register_ce(
        make_settings(cfn_timeout_seconds=0.1), transport=cfn.transport
    )
    assert identity is None
    assert asyncio.get_running_loop().time() - started < 1


async def test_deadline_covers_post_and_patch_together():
    async def handler(request):
        await asyncio.sleep(0.15)
        return conflict() if request.method == "POST" else updated()

    cfn = FakeCfn(handler=handler)
    identity = await register_ce(
        make_settings(cfn_timeout_seconds=0.2), transport=cfn.transport
    )
    assert identity is None  # 0.15 s each is fine alone, not together


async def test_cancellation_is_not_swallowed():
    async def hang(request):
        await asyncio.sleep(5)

    cfn = FakeCfn(handler=hang)
    task = asyncio.create_task(register_ce(make_settings(), transport=cfn.transport))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
