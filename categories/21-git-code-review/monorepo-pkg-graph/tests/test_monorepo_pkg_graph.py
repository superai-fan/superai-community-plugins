"""Unit tests for monorepo_pkg_graph."""

from __future__ import annotations

import json
import pytest

from src.monorepo_pkg_graph import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_version_skew,
    handle_tool_call,
    main,
    plan_build_levels,
    render_workspace_report,
    trace_downstream_impact,
)

WORKSPACE = [
    {"name": "core", "version": "1.0.0", "dependencies": {"pydantic": "2.6.0"}},
    {"name": "utils", "version": "1.0.0", "dependencies": {"pydantic": "2.6.0"}},
    {"name": "api", "version": "1.2.0", "dependencies": {"core": "1.0.0", "pydantic": "2.5.0"}},
    {"name": "web", "version": "2.0.0", "dependencies": {"api": "1.2.0", "utils": "1.0.0"}},
]


def test_plan_build_levels_parallel_waves() -> None:
    res = plan_build_levels(WORKSPACE)
    assert res["has_cycle"] is False
    assert res["level_count"] == 3
    assert res["build_levels"][0] == ["core", "utils"]
    assert res["build_levels"][1] == ["api"]
    assert res["build_levels"][2] == ["web"]


def test_plan_build_levels_detects_cycle() -> None:
    cyclic = [
        {"name": "a", "dependencies": {"b": "1.0"}},
        {"name": "b", "dependencies": {"a": "1.0"}},
    ]
    res = plan_build_levels(cyclic)
    assert res["has_cycle"] is True
    assert res["cycle_blocked_packages"] == ["a", "b"]


def test_detect_version_skew_finds_conflict() -> None:
    res = detect_version_skew(WORKSPACE)
    assert res["has_skew"] is True
    assert res["skew_count"] == 1
    item = res["skewed_dependencies"][0]
    assert item["dependency"] == "pydantic"
    assert item["recommended_version"] == "2.6.0"


def test_trace_downstream_impact_transitive() -> None:
    res = trace_downstream_impact(WORKSPACE, ["core"])
    assert res["downstream_packages"] == ["api", "web"]
    assert res["impact_ratio_pct"] == 75.0
    assert res["distances"] == {"api": 1, "core": 0, "web": 2}


def test_trace_downstream_reports_unknown_package() -> None:
    res = trace_downstream_impact(WORKSPACE, ["core", "ghost"])
    assert res["unknown_packages"] == ["ghost"]


def test_render_workspace_report_markdown_and_mermaid() -> None:
    res = render_workspace_report(WORKSPACE, changed_packages=["core"])
    assert "## Monorepo Workspace Report" in res["markdown"]
    assert "flowchart LR" in res["mermaid"]
    assert "Version Skew Findings" in res["markdown"]
    assert "Downstream Impact" in res["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        plan_build_levels([])
    with pytest.raises(ValueError, match="Duplicate"):
        plan_build_levels([{"name": "x"}, {"name": "x"}])
    with pytest.raises(ValueError):
        trace_downstream_impact(WORKSPACE, "core")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-monorepo-pkg-graph"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("plan_build_levels", {"packages": WORKSPACE})
    assert out["level_count"] == 3

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
