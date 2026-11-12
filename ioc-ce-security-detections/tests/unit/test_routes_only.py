#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import pytest
from fastapi.testclient import TestClient

from ioc_ce_security_detections.main import create_app


@pytest.fixture
def client(settings, state):
    with TestClient(create_app(settings, state, run_checker=False)) as c:
        yield c


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/", "/healthz"])
def test_other_paths_return_404(client, path):
    assert client.get(path).status_code == 404


def test_only_the_known_routes(settings, state):
    app = create_app(settings, state, run_checker=False)
    paths = {getattr(r, "path", None) for r in app.routes}
    # Feature 007 adds the CFN notification endpoint to the original two.
    assert paths == {"/health", "/metrics", "/notification"}


def test_callback_route_is_added_without_exposing_docs(callback_app):
    paths = {getattr(r, "path", None) for r in callback_app.routes}
    assert paths == {"/health", "/metrics", "/callback", "/notification"}


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_docs_stay_disabled_with_callback(client, path):
    assert client.get(path).status_code == 404
