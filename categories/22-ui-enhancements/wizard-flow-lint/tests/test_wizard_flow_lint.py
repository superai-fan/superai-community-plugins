"""Unit tests for superai-wizard-flow-lint."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_step_balance,
    enumerate_wizard_paths,
    handle_tool_call,
    render_wizard_mermaid,
    validate_wizard_graph,
)
from src.wizard_flow_lint import main


def _branching_steps() -> list[dict]:
    return [
        {
            "id": "account",
            "title": "Account",
            "fields": 3,
            "branches": [
                {"label": "Team", "target": "team"},
                {"label": "Solo", "target": "done"},
            ],
        },
        {"id": "team", "title": "Team Setup", "fields": 4, "next": "billing"},
        {"id": "billing", "title": "Billing", "fields": 3, "next": "done"},
        {"id": "done", "title": "Complete", "fields": 0, "terminal": True},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wizard-flow-lint"
    assert [t["name"] for t in TOOL_SPEC] == [
        "validate_wizard_graph",
        "analyze_step_balance",
        "enumerate_wizard_paths",
        "render_wizard_mermaid",
    ]


def test_validate_wizard_graph_valid() -> None:
    res = validate_wizard_graph("account", _branching_steps())
    assert res["valid"] is True
    assert res["score"] == 100
    assert res["reachable_count"] == 4


def test_validate_wizard_graph_catches_unreachable_deadend_and_cycle() -> None:
    steps = [
        {"id": "a", "title": "A", "next": "b"},
        {"id": "b", "title": "B", "next": "a", "allow_back": False},
        {"id": "orphan", "title": "Orphan"},
    ]
    res = validate_wizard_graph("a", steps)
    rules = {i["rule"] for i in res["issues"]}
    assert res["valid"] is False
    assert {"cycle-detected", "unreachable-step", "dead-end", "back-nav-blocked"} <= rules


def test_validate_missing_start_and_target() -> None:
    missing_start = validate_wizard_graph("nope", [{"id": "a", "terminal": True}])
    assert missing_start["valid"] is False
    missing_target = validate_wizard_graph("a", [{"id": "a", "next": "ghost"}])
    assert any(i["rule"] == "missing-target" for i in missing_target["issues"])


def test_enumerate_wizard_paths() -> None:
    res = enumerate_wizard_paths("account", _branching_steps())
    assert res["path_count"] == 2
    assert res["min_length"] == 2
    assert res["max_length"] == 4
    assert all(p["reaches_terminal"] for p in res["paths"])


def test_analyze_step_balance_overloaded_and_drift() -> None:
    steps = _branching_steps()
    steps[1]["fields"] = 10
    res = analyze_step_balance("account", steps, max_fields_per_step=6)
    assert res["balanced"] is False
    assert res["overloaded_steps"][0]["step"] == "team"
    assert res["progress_drift_pct"] == 50.0


def test_render_wizard_mermaid() -> None:
    res = render_wizard_mermaid("account", _branching_steps(), direction="LR")
    m = res["mermaid"]
    assert m.startswith("flowchart LR")
    assert 'account{"Account (3f)"}' in m
    assert 'account -->|"Team"| team' in m
    assert 'done(["Complete"])' in m


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("enumerate_wizard_paths", {"start": "account", "steps": _branching_steps()})
    assert res["path_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
