#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Test setup: the suite needs no model credentials and makes no network call.

Several tests build the model client, which refuses to start without an API key. The key was
taken from a developer's local ``.env``, so the suite failed on a fresh clone and in CI. A
placeholder is set when the environment has none; a key that is set (or a ``.env``) is left alone.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _placeholder_model_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    if not os.environ.get("OPENAI_API_KEY"):
        monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-used")
