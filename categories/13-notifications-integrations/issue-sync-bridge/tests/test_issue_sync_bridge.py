"""Tests for issue-sync-bridge plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import issue_sync_bridge as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-issue-sync-bridge"
    assert manifest["category"] == "通知与集成"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_normalize_github_linear_jira() -> None:
    gh = mod.handle_tool(
        "normalize_issue",
        {
            "tracker": "github",
            "issue": {
                "number": 42,
                "title": "Fix timeout",
                "body": "Retry logic update",
                "state": "open",
                "labels": [{"name": "bug"}, {"name": "priority:high"}],
                "assignee": {"login": "alice"},
            },
        },
    )
    assert gh["ok"] is True
    assert gh["result"]["status"] == "todo"
    assert gh["result"]["priority"] == "high"
    assert gh["result"]["assignee"] == "alice"

    lin = mod.handle_tool(
        "normalize_issue",
        {
            "tracker": "linear",
            "issue": {
                "identifier": "ENG-12",
                "title": "Add docs",
                "description": "Write guide",
                "state": {"name": "In Progress"},
                "priority": 1,
                "labels": {"nodes": [{"name": "documentation"}]},
            },
        },
    )
    assert lin["ok"] is True
    assert lin["result"]["status"] == "in_progress"
    assert lin["result"]["priority"] == "urgent"
    assert lin["result"]["labels"] == ["docs"]

    jira = mod.handle_tool(
        "normalize_issue",
        {
            "tracker": "jira",
            "issue": {
                "key": "SUP-7",
                "fields": {
                    "summary": "Release check",
                    "status": {"name": "Done"},
                    "priority": {"name": "Low"},
                    "labels": ["enhancement"],
                },
            },
        },
    )
    assert jira["ok"] is True
    assert jira["result"]["status"] == "done"
    assert jira["result"]["priority"] == "low"
    assert jira["result"]["labels"] == ["feature"]


def test_translate_fields_across_trackers() -> None:
    resp = mod.handle_tool(
        "translate_fields",
        {
            "source_tracker": "github",
            "target_tracker": "linear",
            "status": "closed",
            "priority": "urgent",
            "labels": ["defect", "docs"],
        },
    )
    assert resp["ok"] is True
    tr = resp["result"]["translated"]
    assert tr["status"] == "Done"
    assert tr["priority"] == 1
    assert tr["labels"] == ["bug", "docs"]


def test_plan_issue_sync_actions_and_idempotency() -> None:
    src = [
        {"external_key": "K-1", "title": "New item", "description": "", "status": "todo", "priority": "high", "labels": ["bug"], "assignee": "", "updated_at": "2026-12-26T10:00:00Z"},
        {"external_key": "K-2", "title": "Same item", "description": "ok", "status": "done", "priority": "low", "labels": [], "assignee": "", "updated_at": "2026-12-26T10:00:00Z"},
        {"external_key": "K-3", "title": "Updated", "description": "v2", "status": "in_progress", "priority": "medium", "labels": [], "assignee": "", "updated_at": "2026-12-26T12:00:00Z"},
        {"external_key": "K-4", "title": "Stale src", "description": "v1", "status": "todo", "priority": "low", "labels": [], "assignee": "", "updated_at": "2026-12-26T09:00:00Z"},
    ]
    dst = [
        {"external_key": "K-2", "title": "Same item", "description": "ok", "status": "done", "priority": "low", "labels": [], "assignee": "", "updated_at": "2026-12-26T10:00:00Z"},
        {"external_key": "K-3", "title": "Updated", "description": "v1", "status": "todo", "priority": "medium", "labels": [], "assignee": "", "updated_at": "2026-12-26T10:00:00Z"},
        {"external_key": "K-4", "title": "Newer dst", "description": "v2", "status": "done", "priority": "low", "labels": [], "assignee": "", "updated_at": "2026-12-26T11:00:00Z"},
    ]
    run1 = mod.handle_tool("plan_issue_sync", {"source_issues": src, "target_issues": dst, "target_tracker": "jira"})
    run2 = mod.handle_tool("plan_issue_sync", {"source_issues": src, "target_issues": dst, "target_tracker": "jira"})
    assert run1["ok"] is True
    assert run1["result"]["actions"] == run2["result"]["actions"]

    by_key = {a["key"]: a for a in run1["result"]["actions"]}
    assert by_key["K-1"]["action"] == "create"
    assert by_key["K-2"]["action"] == "skip"
    assert by_key["K-3"]["action"] == "update"
    assert by_key["K-3"]["target_status"] == "In Progress"
    assert by_key["K-4"]["action"] == "conflict"


def test_error_handling() -> None:
    assert mod.handle_tool("normalize_issue", {"tracker": "bitbucket", "issue": {}})["ok"] is False
    assert mod.handle_tool("translate_fields", {"source_tracker": "github", "target_tracker": "unknown"})["ok"] is False
    assert mod.handle_tool("plan_issue_sync", {"source_issues": "bad", "target_issues": []})["ok"] is False
    assert mod.handle_tool("nope", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "translate_fields",
        "--args",
        json.dumps({"source_tracker": "github", "target_tracker": "jira", "status": "open", "priority": "high"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["translated"]["status"] == "To Do"
