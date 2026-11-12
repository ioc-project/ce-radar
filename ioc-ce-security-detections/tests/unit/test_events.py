#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path

import pytest

from ioc_ce_security_detections.events import EventValidator, SchemaLoadError
from tests.conftest import SCHEMA_PATH, fixture_files

SENTINEL = "SECRET-SENTINEL-123"


def load(path: Path) -> object:
    return json.loads(path.read_text())


@pytest.mark.parametrize("path", fixture_files("valid"), ids=lambda p: p.stem)
def test_valid_fixtures_pass(validator, path):
    assert validator.validate(load(path)) == []


def test_every_schema_event_type_has_a_valid_fixture():
    schema = json.loads(SCHEMA_PATH.read_text())
    types: set[str] = set()
    for name in (
        "sessionEvent",
        "agentEvent",
        "topologyEvent",
        "llmEvent",
        "toolEvent",
        "messageEvent",
        "definitionEvent",
    ):
        t = schema["$defs"][name]["properties"]["type"]
        types.update(t.get("enum", [t.get("const")]))
    assert types == {p.stem for p in fixture_files("valid")}


@pytest.mark.parametrize(
    "path",
    [p for p in fixture_files("invalid") if p.name.startswith("schema_violation__")],
    ids=lambda p: p.stem,
)
def test_invalid_fixtures_fail_with_named_issue(validator, path):
    issues = validator.validate(load(path))
    assert issues
    for i in issues:
        assert i.path.startswith("/") or i.path == ""
        assert i.keyword and i.detail


def issue_for(validator, name):
    p = next(p for p in fixture_files("invalid") if p.stem == f"schema_violation__{name}")
    return validator.validate(load(p))


def test_missing_property_is_named(validator):
    (i,) = issue_for(validator, "missing-session")
    assert (i.path, i.keyword) == ("", "required")
    assert "'session'" in i.detail


def test_tool_without_name_points_at_tool(validator):
    issues = issue_for(validator, "tool-without-name")
    assert any(i.path == "/data/tool" and "'name'" in i.detail for i in issues)


def test_unknown_type_points_at_type(validator):
    issues = issue_for(validator, "unknown-type")
    assert [i.path for i in issues] == ["/type"]


def test_bad_time_and_trace_id_paths(validator):
    assert [i.path for i in issue_for(validator, "bad-time")] == ["/time"]
    assert [i.path for i in issue_for(validator, "bad-trace-id")] == ["/correlation/trace_id"]


def test_errors_never_contain_submitted_values(validator):
    event = load(next(p for p in fixture_files("valid") if p.stem == "tool.started"))
    event["time"] = SENTINEL
    event["event_id"] = 12345
    event["session"]["id"] = SENTINEL
    event["correlation"]["trace_id"] = SENTINEL
    event["correlation"][SENTINEL] = SENTINEL
    event["data"]["tool"] = {"name": 7, SENTINEL: SENTINEL}
    event["data"]["input"] = SENTINEL
    event["type"] = "tool.started"
    event[SENTINEL] = SENTINEL
    issues = validator.validate(event)
    assert issues
    text = json.dumps([i.__dict__ for i in issues])
    assert SENTINEL not in text and "12345" not in text


def test_unknown_type_value_not_echoed(validator):
    event = load(next(p for p in fixture_files("valid") if p.stem == "tool.started"))
    event["type"] = SENTINEL
    text = json.dumps([i.__dict__ for i in validator.validate(event)])
    assert SENTINEL not in text


def test_issue_list_is_capped(validator):
    event = {f"extra{i}": i for i in range(50)}
    event["correlation"] = {f"x{i}": 1 for i in range(50)}
    assert len(validator.validate(event)) <= 10


def test_non_object_is_a_violation(validator):
    assert validator.validate([1, 2])


def test_load_missing_file(tmp_path):
    with pytest.raises(SchemaLoadError, match="IOCCE_EVENT_SCHEMA_PATH"):
        EventValidator.load(tmp_path / "nope.json")


def test_load_not_json_does_not_leak_content(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(f"{{{SENTINEL}")
    with pytest.raises(SchemaLoadError) as exc:
        EventValidator.load(p)
    assert "IOCCE_EVENT_SCHEMA_PATH" in str(exc.value) and SENTINEL not in str(exc.value)


def test_load_invalid_schema_does_not_leak_content(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"type": SENTINEL}))
    with pytest.raises(SchemaLoadError) as exc:
        EventValidator.load(p)
    assert "IOCCE_EVENT_SCHEMA_PATH" in str(exc.value) and SENTINEL not in str(exc.value)
