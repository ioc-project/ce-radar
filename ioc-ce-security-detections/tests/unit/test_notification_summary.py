#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import pytest

from ioc_ce_security_detections.notification import format_mas_summary
from tests.fake_cfn import sample_mas


def test_summary_shows_requested_details_without_raw_documents():
    result = format_mas_summary(sample_mas())
    assert "id=mas-one name=Trip planner workspace_id=workspace-one" in result
    assert "Description: Plans a journey." in result
    assert "Agents (2):" in result
    assert "id=moderator | name=Moderator | description=Routes questions." in result
    assert "id=reader | name=not supplied | description=not supplied" in result
    assert "provided=available, observed=disabled" in result
    assert "source=provided completeness=partial" in result
    assert "entry (start)" in result and "exit (end)" in result
    assert "moderator (agent) | tools=not supplied" in result
    assert "reader (agent) | tools=read" in result
    assert "moderator -> reader (delegation, conditional)" in result
    assert "id=read | name=native_read | description=Read a document." in result
    assert "MCP binding: server=documents tool=native_read" in result
    assert "Args:" not in result
    assert "secret-" not in result
    assert "{" not in result


@pytest.mark.parametrize(
    "optional",
    [
        {},
        {
            "description": None,
            "agents": None,
            "tools": None,
            "topologies": None,
            "topology_sources": None,
        },
    ],
)
def test_missing_and_null_optional_collections_are_unspecified(optional):
    result = format_mas_summary({"id": "legacy", "name": "Legacy", **optional})
    for section in ("Description", "Agents", "Topology sources", "Topologies", "Tools"):
        assert f"{section}: not supplied" in result
    assert "Agents (0)" not in result


def test_explicit_empty_lists_and_declared_empty_graph_are_distinct():
    result = format_mas_summary({"agents": [], "tools": [], "topologies": []})
    assert "Agents: none" in result and "Tools: none" in result and "Topologies: none" in result
    result = format_mas_summary(
        {
            "topologies": [
                {"source": "provided", "completeness": "complete", "nodes": [], "edges": []}
            ]
        }
    )
    assert "Topologies (1):" in result and "source=provided completeness=complete" in result
    assert "Nodes: none" in result and "Edges: none" in result


def test_minimal_entries_have_readable_defaults():
    result = format_mas_summary(
        {
            "agents": [{"agent_id": "a"}],
            "tools": [{"tool_id": "t", "definition": None, "provider": None}],
            "topologies": [
                {
                    "nodes": [{"id": "a", "tool_ids": []}, {"id": "b", "tool_ids": None}],
                    "edges": [{"source": "a", "target": "b"}],
                }
            ],
        }
    )
    assert "id=a | name=not supplied | description=not supplied" in result
    assert "id=t | name=not supplied | description=not supplied" in result
    assert "a (agent) | tools=none" in result
    assert "b (agent) | tools=not supplied" in result
    assert "a -> b" in result


@pytest.mark.parametrize("junk", [None, "text", 7, [], [1, "x", None]])
def test_wrong_typed_input_never_raises(junk):
    result = format_mas_summary(
        {"id": junk, "agents": junk, "tools": junk, "topologies": junk, "topology_sources": junk}
    )
    assert "[Notification] MAS details" in result
    assert format_mas_summary(junk).startswith("[Notification] MAS details")


def test_each_topology_source_is_summarized_independently():
    result = format_mas_summary(
        {
            "topology_sources": {
                "provided": {"status": "absent"},
                "observed": {"status": "available"},
            },
            "topologies": [
                {
                    "source": "observed",
                    "completeness": "partial",
                    "nodes": [{"id": "seen"}],
                    "edges": [],
                }
            ],
        }
    )
    assert "provided=absent, observed=available" in result
    assert "source=observed completeness=partial" in result and "seen (agent)" in result
    assert "source=provided" not in result
