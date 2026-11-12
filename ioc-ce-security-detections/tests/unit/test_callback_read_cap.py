#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from ioc_ce_security_detections.callback import read_capped


class FakeRequest:
    def __init__(self, chunks, headers=None):
        self.headers = headers or {}
        self._chunks = chunks
        self.yielded = 0

    async def stream(self):
        for chunk in self._chunks:
            self.yielded += 1
            yield chunk


async def test_stops_reading_once_over_the_limit():
    req = FakeRequest([b"x" * 100] * 1000)
    assert await read_capped(req, 250) is None  # type: ignore[arg-type]
    assert req.yielded == 3  # limit plus at most one chunk


async def test_declared_length_refuses_without_reading():
    req = FakeRequest([b"x"], headers={"content-length": "999"})
    assert await read_capped(req, 250) is None  # type: ignore[arg-type]
    assert req.yielded == 0


async def test_body_at_limit_is_returned():
    req = FakeRequest([b"a" * 100, b"b" * 150])
    assert await read_capped(req, 250) == b"a" * 100 + b"b" * 150  # type: ignore[arg-type]
