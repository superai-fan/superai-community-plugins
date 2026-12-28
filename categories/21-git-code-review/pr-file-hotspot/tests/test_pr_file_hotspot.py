"""Unit tests for pr-file-hotspot."""

from __future__ import annotations

import json
import pytest

from src.pr_file_hotspot import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    rank_file_hotspots,
    render_hotspot_radar,
    score_pr_touch_risk,
    summarize_directory_risk,
)


SAMPLE_COMMITS = [
    {"title": "fix: auth token race", "author": "alice", "files": [{"path": "src/auth/token.py", "churn": 80}]},
    {"title": "hotfix: auth crash", "author": "bob", "files": [{"path": "src/auth/token.py", "churn": 60}]},
    {"title": "fix: edge case in token", "author": "carol", "files": [{"path": "src/auth/token.py", "churn": 50}]},
    {"title": "feat: add readme note", "author": "alice", "files": [{"path": "docs/guide.md", "churn": 10}]},
    {"title": "refactor: helper", "author": "dave", "files": [{"path": "src/utils/fmt.py", "churn": 25}]},
]


def test_rank_file_hotspots_places_buggy_high_churn_file_first():
    res = rank_file_hotspots(SAMPLE_COMMITS)
    assert res["total_files"] == 3
    top = res["hotspots"][0]
    assert top["path"] == "src/auth/token.py"
    assert top["risk_band"] == "critical"
    assert top["bugfix_ratio_pct"] == 100.0
    assert top["action"] == "require_senior_review_and_refactor"


def test_score_pr_touch_risk_flags_hotspot_hit():
    pr = score_pr_touch_risk(SAMPLE_COMMITS, ["src/auth/token.py", "src/new_file.py"])
    assert pr["known_hotspot_hits"] == 1
    assert pr["new_or_unseen_files"] == ["src/new_file.py"]
    assert pr["requires_extra_review"] is True


def test_summarize_directory_risk_rolls_up_correctly():
    dirs = summarize_directory_risk(SAMPLE_COMMITS, depth=2)
    assert dirs["directories"][0]["directory"] == "src/auth"
    assert dirs["directories"][0]["total_bugfix_commits"] == 3


def test_render_hotspot_radar_markdown():
    rep = render_hotspot_radar(SAMPLE_COMMITS, repo_name="core-api")
    md = rep["markdown"]
    assert "# File Hotspot Radar: core-api" in md
    assert "`src/auth/token.py`" in md
    assert "Directory Rollup" in md


def test_string_file_list_and_min_commits_filter():
    commits = [
        {"title": "fix: a", "author": "x", "files": ["a.py"]},
        {"title": "fix: b", "author": "y", "files": ["a.py"]},
        {"title": "feat: c", "author": "z", "files": ["b.py"]},
    ]
    res = rank_file_hotspots(commits, min_commits=2)
    assert [h["path"] for h in res["hotspots"]] == ["a.py"]


def test_empty_commits_handled_gracefully():
    assert rank_file_hotspots([])["total_files"] == 0
    pr = score_pr_touch_risk([], ["src/app.py"])
    assert pr["requires_extra_review"] is False


def test_validation_errors():
    with pytest.raises(ValueError, match="must be a list"):
        rank_file_hotspots("bad")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("summarize_directory_risk", {"commits": SAMPLE_COMMITS})
    assert res["directory_count"] == 3
    assert PLUGIN_ID == "superai-pr-file-hotspot"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "rank_file_hotspots",
        "score_pr_touch_risk",
        "summarize_directory_risk",
        "render_hotspot_radar",
    }
