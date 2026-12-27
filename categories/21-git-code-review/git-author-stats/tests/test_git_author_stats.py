"""Unit tests for git-author-stats."""

from __future__ import annotations

import json
import pytest

from src.git_author_stats import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_timezone_overlap,
    build_review_pair_graph,
    compute_bus_factor,
    handle_tool_call,
    main,
    render_collab_report,
)


COMMITS = [
    {"author": "alice", "module": "core"},
    {"author": "alice", "module": "core"},
    {"author": "alice", "module": "core"},
    {"author": "bob", "module": "core"},
    {"author": "bob", "module": "ui"},
    {"author": "carol", "module": "ui"},
]

CONTRIBUTORS = [
    {"name": "alice", "tz_offset": 8},
    {"name": "bob", "tz_offset": 1},
    {"name": "carol", "tz_offset": -5},
]

REVIEWS = [
    {"author": "alice", "reviewer": "bob"},
    {"author": "alice", "reviewer": "bob"},
    {"author": "alice", "reviewer": "bob"},
    {"author": "bob", "reviewer": "alice"},
    {"author": "carol", "reviewer": "bob"},
]


def test_compute_bus_factor_flags_single_owner_module():
    res = compute_bus_factor(COMMITS)
    by_mod = {m["module"]: m for m in res["modules"]}
    assert by_mod["core"]["bus_factor"] == 1
    assert by_mod["core"]["risk"] == "critical"
    assert by_mod["ui"]["bus_factor"] == 1
    assert res["at_risk_module_count"] == 2


def test_analyze_timezone_overlap_computes_windows():
    tz = analyze_timezone_overlap(CONTRIBUTORS, work_start_hour=9, work_end_hour=18)
    assert tz["contributor_count"] == 3
    assert tz["all_overlap_hour_count"] == 0
    ab = next(p for p in tz["pairs"] if set(p["pair"]) == {"alice", "bob"})
    assert ab["overlap_hours"] == 2


def test_build_review_pair_graph_detects_silo_and_reciprocal():
    g = build_review_pair_graph(REVIEWS)
    assert g["edge_count"] == 3
    assert g["silo_count"] == 1
    assert g["reciprocal_pair_count"] == 1
    assert g["silo_alerts"][0]["author"] == "alice"


def test_render_collab_report_markdown():
    rep = render_collab_report(COMMITS, reviews=REVIEWS, contributors=CONTRIBUTORS, repo_name="team-repo")
    md = rep["markdown"]
    assert "# Contributor Collaboration Report: team-repo" in md
    assert "Timezone Overlap" in md
    assert "Review Pair Graph" in md


def test_empty_inputs_handled_gracefully():
    assert compute_bus_factor([])["module_count"] == 0
    assert analyze_timezone_overlap([])["contributor_count"] == 0
    assert build_review_pair_graph([])["edge_count"] == 0


def test_invalid_tz_offset_raises():
    with pytest.raises(ValueError, match="Invalid UTC offset"):
        analyze_timezone_overlap([{"name": "mars", "tz_offset": 20}])


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty 'author'"):
        compute_bus_factor([{"module": "core"}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("build_review_pair_graph", {"reviews": REVIEWS})
    assert res["silo_count"] == 1
    assert PLUGIN_ID == "superai-git-author-stats"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "compute_bus_factor",
        "analyze_timezone_overlap",
        "build_review_pair_graph",
        "render_collab_report",
    }
