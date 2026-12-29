"""Unit tests for semver-bump-plan."""

from __future__ import annotations

import json
import pytest

from src.semver_bump_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_release_waves,
    detect_version_cycles,
    handle_tool_call,
    main,
    plan_workspace_bumps,
    render_bump_plan_md,
)


WORKSPACE = [
    {"name": "core", "version": "1.2.0", "deps": []},
    {"name": "sdk", "version": "1.1.0", "deps": ["core"]},
    {"name": "cli", "version": "1.0.5", "deps": ["sdk"]},
    {"name": "docs-site", "version": "2.0.0", "deps": []},
]


def test_independent_cascade_minor_and_patch():
    plan = plan_workspace_bumps(WORKSPACE, {"core": "minor"}, mode="independent")
    by_name = {p["name"]: p for p in plan["packages"]}
    assert by_name["core"]["next_version"] == "1.3.0"
    assert by_name["sdk"]["next_version"] == "1.1.1"
    assert by_name["cli"]["next_version"] == "1.0.6"
    assert by_name["docs-site"]["bump"] == "none"
    assert plan["changed_count"] == 3


def test_independent_cascade_major_propagates():
    plan = plan_workspace_bumps(WORKSPACE, {"core": "major"}, mode="independent")
    by_name = {p["name"]: p for p in plan["packages"]}
    assert by_name["core"]["next_version"] == "2.0.0"
    assert by_name["sdk"]["next_version"] == "2.0.0"
    assert by_name["cli"]["next_version"] == "2.0.0"


def test_fixed_mode_lockstep_bumps_all_packages():
    plan = plan_workspace_bumps(WORKSPACE, {"sdk": "minor"}, mode="fixed")
    assert plan["changed_count"] == 4
    versions = {p["next_version"] for p in plan["packages"]}
    assert versions == {"2.1.0"}


def test_compute_release_waves_orders_deps_first():
    waves = compute_release_waves(WORKSPACE, only_packages=["core", "sdk", "cli"])
    assert waves["has_cycle"] is False
    assert [w["packages"] for w in waves["waves"]] == [["core"], ["sdk"], ["cli"]]


def test_detect_version_cycles_finds_loop():
    cyclic = [
        {"name": "alpha", "version": "1.0.0", "deps": ["beta"]},
        {"name": "beta", "version": "1.0.0", "deps": ["alpha"]},
    ]
    res = detect_version_cycles(cyclic)
    assert res["has_cycles"] is True
    assert res["cycle_count"] == 1
    waves = compute_release_waves(cyclic)
    assert waves["has_cycle"] is True


def test_render_bump_plan_md_contains_waves_and_table():
    rep = render_bump_plan_md(WORKSPACE, {"core": "minor"}, workspace_name="super-mono")
    md = rep["markdown"]
    assert "# Workspace Bump Plan: super-mono" in md
    assert "Release Waves" in md
    assert "`core`" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="Invalid SemVer"):
        plan_workspace_bumps([{"name": "bad", "version": "1.2", "deps": []}], {})
    with pytest.raises(ValueError, match="Unknown package"):
        plan_workspace_bumps(WORKSPACE, {"ghost": "patch"})
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("detect_version_cycles", {"packages": WORKSPACE})
    assert res["has_cycles"] is False
    assert PLUGIN_ID == "superai-semver-bump-plan"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "plan_workspace_bumps",
        "compute_release_waves",
        "detect_version_cycles",
        "render_bump_plan_md",
    }
