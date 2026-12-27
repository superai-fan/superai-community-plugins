"""Tests for branch-hygiene-audit plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import branch_hygiene_audit as mod  # noqa: E402


SAMPLE_BRANCHES = [
    {"name": "main", "is_default": True, "last_commit_date": "2026-12-25"},
    {"name": "feat/login-ui", "merged": True, "has_upstream": True, "last_commit_date": "2026-10-01"},
    {"name": "myRandomBranch", "merged": False, "ahead": 3, "behind": 80, "last_commit_date": "2026-08-01"},
    {"name": "chore/old-exp", "is_orphan": True, "last_commit_date": "2026-05-01"},
    {"name": "fix/gone-remote", "upstream_gone": True, "last_commit_date": "2026-12-20"},
]

SAMPLE_COMMITS = [
    {"sha": "aaa111222", "subject": "feat(api): add paginated search endpoint", "files_changed": 4, "insertions": 80, "deletions": 20},
    {"sha": "bbb333444", "subject": "WIP: half done", "files_changed": 3, "insertions": 40, "deletions": 5},
    {"sha": "ccc555666", "subject": "update", "files_changed": 30, "insertions": 900, "deletions": 120},
    {"sha": "ddd777888", "subject": "Merge pull request #12", "is_merge": True, "files_changed": 50, "insertions": 2000, "deletions": 500},
]


def test_audit_branches_detects_all_issues():
    res = mod.audit_branches(SAMPLE_BRANCHES, reference_date="2026-12-26", stale_days=30)
    assert res["execution_policy"] == "suggestions_only_no_execution"
    rules = {f["rule"] for f in res["findings"]}
    assert "merged-branch" in rules
    assert "stale-branch" in rules
    assert "naming-convention" in rules
    assert "orphan-branch" in rules
    assert "heavily-diverged" in rules
    assert "upstream-gone" in rules
    assert any("git branch -d feat/login-ui" in s["command_suggestion"] for s in res["cleanup_suggestions"])
    assert all(f["branch"] != "main" for f in res["findings"])


def test_audit_commits_ignores_merges_and_flags_hygiene():
    res = mod.audit_commits(SAMPLE_COMMITS)
    assert res["commits_audited"] == 4
    rules = {f["rule"] for f in res["findings"]}
    assert "wip-commit" in rules
    assert "oversized-commit" in rules
    assert "poor-commit-message" in rules
    assert all(f["sha"] != "ddd7778" for f in res["findings"])


def test_generate_hygiene_report_scoring_and_markdown():
    clean_rep = mod.generate_hygiene_report(
        branches=[{"name": "main", "is_default": True, "last_commit_date": "2026-12-26"}],
        commits=[{"sha": "1234567", "subject": "feat(core): clean modular change", "files_changed": 2, "insertions": 20, "deletions": 5}],
        reference_date="2026-12-26",
    )
    assert clean_rep["score"] == 100
    assert clean_rep["grade"] == "A"

    dirty_rep = mod.generate_hygiene_report(SAMPLE_BRANCHES, SAMPLE_COMMITS, reference_date="2026-12-26")
    assert dirty_rep["score"] < 60
    assert "Cleanup Command Suggestions" in dirty_rep["markdown"]


def test_invalid_inputs_return_errors():
    assert mod.handle_tool("audit_branches", {})["ok"] is False
    assert mod.handle_tool("audit_branches", {"branches": [], "reference_date": "not-a-date"})["ok"] is False
    assert mod.handle_tool("audit_branches", {"branches": [], "naming_pattern": "[bad"})["ok"] is False
    assert mod.handle_tool("audit_commits", {"commits": "wrong"})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_handle_tool_dispatch_success():
    res = mod.handle_tool(
        "generate_hygiene_report",
        {"branches": SAMPLE_BRANCHES, "commits": SAMPLE_COMMITS, "reference_date": "2026-12-26"},
    )
    assert res["ok"] is True
    assert "markdown" in res["result"]


def test_cli_main_and_manifest(capsys):
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-branch-hygiene-audit"
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "audit_commits",
        "--args",
        json.dumps({"commits": SAMPLE_COMMITS}),
    ])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True

    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-branch-hygiene-audit"
    assert manifest["category"] == "Git 与代码评审"
    assert manifest["execution_mode"] == "local_bridge"
    assert len(manifest) == 14
