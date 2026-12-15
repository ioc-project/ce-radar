#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The ``config`` item kind: namespace and the session-less item (FR-001, FR-003, FR-008)."""

from uuid import UUID

import pytest

from ioc_radar.store import ITEM_KINDS, STORE_NAMESPACE, build_config_item, item_namespace

CE_ID = "bbb8abd7-982b-4d07-908d-bc0204930d30"


def test_config_is_an_item_kind_in_its_own_namespace():
    assert "config" in ITEM_KINDS
    assert item_namespace("config") == f"{STORE_NAMESPACE}.config" == "ioc.ce.radar.config"


def test_an_unknown_kind_still_raises():
    with pytest.raises(ValueError):
        item_namespace("configs")


def test_the_default_item_has_no_session_or_mas_id():
    body = build_config_item(CE_ID, "default", {"a": 1}).to_dict()
    assert body["namespace"] == "ioc.ce.radar.config"
    assert body["key"] == "default"
    assert UUID(body["ce_id"]) == UUID(CE_ID)
    assert body["value"] == {"a": 1}
    assert "metadata" not in body or body["metadata"] == {}


def test_an_application_item_carries_its_mas_id():
    body = build_config_item(CE_ID, "mas-1", {"a": 1}, mas_id="mas-1").to_dict()
    assert body["key"] == "mas-1"
    assert body["metadata"] == {"mas_id": "mas-1"}


def test_a_ce_id_that_is_not_a_uuid_raises():
    with pytest.raises(ValueError):
        build_config_item("nope", "default", {})
