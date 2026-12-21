#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""What RADAR writes in ``ioc.ce.radar.config`` follows the contract it shares with the detection
UI (``frontend/spec/radar-config.schema.yaml``; specs/2026-12-21-config-enforcement, FR-005,
SC-004)."""

from pathlib import Path

import httpx
import jsonschema
import pytest
import yaml

from ioc_radar.config import Settings
from ioc_radar.scope_api import ScopeApi
from ioc_radar.store import item_namespace
from ioc_radar.store_config import ApplicationConfigRegistrar, ServerConfig, plan_default
from tests.fake_scope import FakeScope

CE_ID = "bbb8abd7-982b-4d07-908d-bc0204930d30"
SCHEMA_PATH = Path(__file__).resolve().parents[3] / "frontend" / "spec" / "radar-config.schema.yaml"


def startup() -> Settings:
    return Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")


def validate(value: dict, kind: str) -> None:
    schema = yaml.safe_load(SCHEMA_PATH.read_text(encoding="utf-8"))
    schema.pop("anyOf", None)
    schema["$ref"] = f"#/$defs/{kind}"
    jsonschema.Draft202012Validator(schema).validate(value)


@pytest.mark.parametrize("case", ["absent", "partial", "without_rule"])
def test_the_default_radar_writes_follows_the_contract(case):
    stored = {
        "absent": None,
        "partial": {"check_interval_seconds": 3},
        "without_rule": ServerConfig.from_settings(startup()).model_dump(),
    }[case]
    plan = plan_default(startup(), found=stored is not None, value=stored)
    assert plan.write is not None and "enforcement" in plan.write
    validate(plan.write, "default")


async def test_the_application_item_radar_writes_follows_the_contract():
    scope = FakeScope()
    client = ScopeApi("http://scope.test:8000", 5.0, transport=httpx.MockTransport(scope))
    await ApplicationConfigRegistrar(startup()).ensure(client, CE_ID, "mas-1")
    item = next(i for i in scope.stored if i["namespace"] == item_namespace("config"))
    assert "enforcement" in item["value"]
    validate(item["value"], "application")
