"""Unit tests for repo-size-budget."""

from __future__ import annotations

import json
import pytest

from src.repo_size_budget import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_repo_size,
    breakdown_by_extension,
    handle_tool_call,
    main,
    recommend_lfs_rules,
    render_size_report,
)


SAMPLE_FILES = [
    {"path": "src/main.py", "size_bytes": 12000},
    {"path": "models/weights.bin", "size_bytes": 15 * 1024 * 1024},
    {"path": "assets/banner.png", "size_bytes": 2 * 1024 * 1024},
    {"path": "dist/bundle.js", "size_bytes": 400000},
    {"path": "src/cache.pyc", "size_bytes": 8192},
    {"path": "media/demo.mp4", "size_bytes": 30 * 1024 * 1024, "tracked_lfs": True},
]


def test_audit_repo_size_flags_hard_soft_and_artifacts():
    res = audit_repo_size(SAMPLE_FILES)
    assert res["passed"] is False
    assert res["file_count"] == 6
    rules = {(v["path"], v["rule"]) for v in res["violations"]}
    assert ("models/weights.bin", "hard_file_limit") in rules
    assert ("assets/banner.png", "soft_file_limit") in rules
    assert ("dist/bundle.js", "tracked_artifact") in rules
    assert ("src/cache.pyc", "tracked_artifact") in rules
    # LFS-tracked file should not trigger size limit violation.
    assert ("media/demo.mp4", "hard_file_limit") not in rules


def test_audit_repo_size_flags_total_budget_exceeded():
    res = audit_repo_size(SAMPLE_FILES, policy={"total_budget_bytes": 5 * 1024 * 1024})
    assert res["total_over_budget"] is True
    assert any(v["rule"] == "total_budget_exceeded" for v in res["violations"])


def test_recommend_lfs_rules_generates_gitattributes_and_gitignore():
    rec = recommend_lfs_rules(SAMPLE_FILES)
    assert "*.bin filter=lfs diff=lfs merge=lfs -text" in rec["gitattributes_lines"]
    assert "assets/banner.png filter=lfs diff=lfs merge=lfs -text" in rec["gitattributes_lines"]
    assert "dist/" in rec["gitignore_patterns"]
    assert "*.pyc" in rec["gitignore_patterns"]


def test_breakdown_by_extension_and_directory():
    bd = breakdown_by_extension(SAMPLE_FILES, top_n=4)
    assert bd["by_extension"][0]["extension"] == ".mp4"
    assert bd["by_directory"][0]["directory"] == "media"
    assert bd["total_bytes"] > 45 * 1024 * 1024


def test_render_size_report_markdown():
    rep = render_size_report(SAMPLE_FILES, repo_name="ml-toolkit")
    md = rep["markdown"]
    assert "# Repository Size Budget Report: ml-toolkit" in md
    assert "Suggested `.gitattributes` LFS Rules" in md
    assert "Suggested `.gitignore` Patterns" in md


def test_supports_size_mb_and_kb_inputs():
    res = audit_repo_size([{"path": "data/sample.csv", "size_mb": 2.0}])
    assert res["total_bytes"] == 2 * 1024 * 1024


def test_validation_errors():
    with pytest.raises(ValueError, match="hard_file_bytes"):
        audit_repo_size([], policy={"soft_file_bytes": 1000, "hard_file_bytes": 500})
    with pytest.raises(ValueError, match="non-empty 'path'"):
        audit_repo_size([{"size_bytes": 10}])
    with pytest.raises(ValueError, match="requires 'size_bytes'"):
        audit_repo_size([{"path": "a.txt"}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("recommend_lfs_rules", {"files": SAMPLE_FILES})
    assert res["lfs_rule_count"] == 2
    assert PLUGIN_ID == "superai-repo-size-budget"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "audit_repo_size",
        "recommend_lfs_rules",
        "breakdown_by_extension",
        "render_size_report",
    }
