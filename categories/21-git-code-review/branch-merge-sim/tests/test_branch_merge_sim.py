"""Unit tests for branch_merge_sim."""

from __future__ import annotations

import json
import pytest

from src.branch_merge_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_branch_drift,
    estimate_cherry_pick_lag,
    handle_tool_call,
    main,
    render_train_plan,
    simulate_release_train,
)

BRANCHES = [
    {"name": "feat/base-api", "files": ["src/api.py"], "behind": 2, "age_days": 3, "priority": 1, "ci_green": True},
    {"name": "feat/ext-api", "files": ["src/api.py", "src/ext.py"], "behind": 4, "age_days": 5, "priority": 2, "depends_on": ["feat/base-api"], "ci_green": True},
    {"name": "feat/docs", "files": ["README.md"], "behind": 1, "age_days": 1, "priority": 3, "ci_green": True},
    {"name": "feat/red-ci", "files": ["src/old.py"], "behind": 22, "age_days": 20, "priority": 4, "ci_green": False},
]


def test_analyze_branch_drift_flags_stale_and_overlap() -> None:
    res = analyze_branch_drift(BRANCHES, stale_behind_threshold=15, stale_age_days=14.0)
    assert res["stale_count"] == 1
    assert res["high_risk_count"] == 1
    assert res["branches"][0]["name"] == "feat/red-ci"


def test_simulate_release_train_honors_deps_and_ci() -> None:
    res = simulate_release_train(BRANCHES, require_ci_green=True)
    assert res["train_size"] == 3
    assert res["deferred_count"] == 1
    assert res["deferred"][0]["name"] == "feat/red-ci"
    order = res["merge_order"]
    assert order.index("feat/base-api") < order.index("feat/ext-api")


def test_simulate_release_train_respects_max_size() -> None:
    res = simulate_release_train(BRANCHES, max_train_size=2, require_ci_green=True)
    assert res["train_size"] == 2
    assert res["deferred_count"] == 2


def test_simulate_release_train_detects_dep_cycle() -> None:
    cyclic = [
        {"name": "b1", "files": ["a.py"], "depends_on": ["b2"]},
        {"name": "b2", "files": ["b.py"], "depends_on": ["b1"]},
    ]
    res = simulate_release_train(cyclic)
    assert res["train_size"] == 0
    assert res["deferred_count"] == 2


def test_estimate_cherry_pick_lag_prioritizes_urgent() -> None:
    commits = [
        {"sha": "c1", "subject": "docs tweak", "age_days": 10.0, "labels": []},
        {"sha": "c2", "subject": "security fix", "age_days": 2.0, "labels": ["security"]},
        {"sha": "c3", "subject": "already ported", "age_days": 1.0, "labels": []},
    ]
    res = estimate_cherry_pick_lag(commits, release_shas=["c3"], release_branch="release/2.0")
    assert res["missing_count"] == 2
    assert res["urgent_missing_count"] == 1
    assert res["missing_commits"][0]["sha"] == "c2"
    assert res["max_lag_days"] == 10.0


def test_render_train_plan_markdown_and_mermaid() -> None:
    res = render_train_plan(BRANCHES)
    assert "## Release Train Boarding Plan" in res["markdown"]
    assert "flowchart LR" in res["mermaid"]
    assert "Deferred Branches" in res["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        analyze_branch_drift([])
    with pytest.raises(ValueError, match="Duplicate"):
        simulate_release_train([{"name": "x"}, {"name": "x"}])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-branch-merge-sim"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("simulate_release_train", {"branches": BRANCHES})
    assert out["train_size"] == 3

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
