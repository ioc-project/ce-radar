#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""``list_store_items`` without a session: configuration items carry no session id."""

from uuid import UUID

import httpx

from ioc_radar.scope_api import ScopeApi

CE_ID = "11111111-1111-1111-1111-111111111111"


async def _params(**kwargs) -> dict[str, str]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[])

    api = ScopeApi("http://scope.test:8000", 5.0, transport=httpx.MockTransport(handler))
    try:
        await api.list_store_items(ce_id=UUID(CE_ID), namespace="n", key="k", **kwargs)
    finally:
        await api.aclose()
    return dict(seen[0].url.params)


async def test_without_a_session_id_no_metadata_filter_is_sent():
    assert await _params() == {"ce_id": CE_ID, "namespace": "n", "key": "k"}


async def test_with_a_session_id_the_filter_is_still_sent():
    params = await _params(session_id="s1")
    assert params["metadata.session_id"] == "s1"
