"""Unit tests for commit_graph_stats."""

from __future__ import annotations

import json
import pytest

from src.commit_graph_stats import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_code_churn,
    build_onboarding_risk_report,
    compute_bus_factor,
    detect_temporal_coupling,
    handle_tool_call,
    main,
)

COMMITS = [
    {"sha": "c1", "author": "alice", "files": [{"path": "core/engine.py", "added": 120, "removed": 10}, {"path": "core/config.py", "added": 40, "removed": 0}]},
    {"sha": "c2", "author": "alice", "files": [{"path": "core/engine.py", "added": 30, "removed": 15}, {"path": "core/config.py", "added": 10, "removed": 5}]},
    {"sha": "c3", "author": "alice", "files": [{"path": "core/engine.py", "added": 50, "removed": 20}, {"path": "core/config.py", "added": 8, "removed": 2}]},
    {"sha": "c4", "author": "alice", "files": [{"path": "ui/view.py", "added": 20, "removed": 5}]},
    {"sha": "c5", "author": "bob", "files": [{"path": "ui/view.py", "added": 10, "removed": 2}]},
    {"sha": "c6", "author": "alice", "files": [{"path": "core/engine.py", "added": 15, "removed": 5}]},
]


def test_compute_bus_factor_and_silos() -> None:
    res = compute_bus_factor(COMMITS, coverage_ratio=0.5, silo_threshold_pct=80.0)
    assert res["bus_factor"] == 1
    assert res["author_count"] == 2
    silo_paths = {s["path"] for s in res["knowledge_silos"]}
    assert "core/engine.py" in silo_paths
    assert "core/config.py" in silo_paths
    assert "ui/view.py" not in silo_paths
    assert res["directory_bus_factors"]["core"]["bus_factor"] == 1


def test_compute_bus_factor_balanced_team() -> None:
    balanced = [
        {"author": "a", "files": ["x.py"]},
        {"author": "b", "files": ["x.py"]},
        {"author": "c", "files": ["x.py"]},
        {"author": "d", "files": ["x.py"]},
    ]
    res = compute_bus_factor(balanced, coverage_ratio=0.75)
    assert res["bus_factor"] == 3
    assert res["silo_count"] == 0


def test_analyze_code_churn_ranking() -> None:
    res = analyze_code_churn(COMMITS, top_n=2)
    assert res["file_count"] == 3
    assert len(res["hotspots"]) == 2
    assert res["hotspots"][0]["path"] == "core/engine.py"
    assert res["hotspots"][0]["commits"] == 4
    assert res["hotspots"][0]["total_lines_changed"] == 265


def test_detect_temporal_coupling_finds_pair() -> None:
    res = detect_temporal_coupling(COMMITS, min_cochanges=2, min_confidence=0.6)
    assert res["pair_count"] == 1
    pair = res["pairs"][0]
    assert {pair["file_a"], pair["file_b"]} == {"core/engine.py", "core/config.py"}
    assert pair["cochanges"] == 3


def test_detect_temporal_coupling_skips_bulk_commits() -> None:
    bulk = [{"author": "bot", "files": [f"f{i}.py" for i in range(30)]}]
    res = detect_temporal_coupling(bulk, max_files_per_commit=20)
    assert res["skipped_bulk_commits"] == 1
    assert res["pair_count"] == 0


def test_build_onboarding_risk_report_high() -> None:
    res = build_onboarding_risk_report(COMMITS)
    assert res["onboarding_risk"] == "high"
    assert res["bus_factor"] == 1
    assert len(res["recommendations"]) >= 2


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        compute_bus_factor([])
    with pytest.raises(ValueError):
        compute_bus_factor(COMMITS, coverage_ratio=1.5)
    with pytest.raises(ValueError):
        analyze_code_churn(COMMITS, top_n=0)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-commit-graph-stats"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("compute_bus_factor", {"commits": COMMITS})
    assert out["bus_factor"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
