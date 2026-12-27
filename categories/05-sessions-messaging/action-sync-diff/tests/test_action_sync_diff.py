"""Tests for action-sync-diff plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import action_sync_diff as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-action-sync-diff"
    assert manifest["slug"] == "action-sync-diff"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_diff_action_snapshots_all_transitions() -> None:
    prev = [
        {"id": "A1", "text": "Ship API docs", "owner": "Alice", "due_date": "2026-05-04"},
        {"id": "A2", "text": "Audit webhook retries", "owner": "Bob", "due_date": "2026-05-03"},
        {"id": "A3", "text": "Remove unused flag", "owner": "Carol", "due_date": "2026-05-10"},
    ]
    curr = [
        {"id": "A1", "text": "Ship API docs", "owner": "Alice", "due_date": "2026-05-04", "status": "done"},
        {"id": "A2", "text": "Audit webhook retries", "owner": "Dave", "due_date": "2026-05-05"},
        {"id": "A4", "text": "Verify staging backup", "owner": "Eve", "due_date": "2026-05-12"},
    ]
    res = mod.diff_action_snapshots(prev, curr, as_of_date="2026-05-06")
    c = res["counts"]
    assert c["completed"] == 1
    assert c["added"] == 1
    assert c["dropped"] == 1
    assert c["reassigned"] == 1
    assert c["due_slipped"] == 1
    assert c["overdue"] == 1
    assert res["due_slipped"][0]["slip_days"] == 2


def test_diff_matches_by_fuzzy_similarity_without_id() -> None:
    prev = [{"text": "Update billing migration guide", "owner": "Alice"}]
    curr = [{"text": "Update billing migration guide!", "owner": "Alice", "status": "done"}]
    res = mod.diff_action_snapshots(prev, curr)
    assert res["counts"]["completed"] == 1
    assert res["counts"]["dropped"] == 0


def test_detect_overdue_and_stalled_across_snapshots() -> None:
    snaps = [
        {"date": "2026-04-20", "items": [{"id": "T1", "text": "Fix retry loop", "owner": "Bob", "due_date": "2026-04-25"}]},
        {"date": "2026-04-27", "items": [{"id": "T1", "text": "Fix retry loop", "owner": "Bob", "due_date": "2026-04-25"}]},
        {"date": "2026-05-04", "items": [{"id": "T1", "text": "Fix retry loop", "owner": "Bob", "due_date": "2026-04-25"}]},
    ]
    out = mod.detect_overdue_and_stalled(snaps, as_of_date="2026-05-05", stalled_threshold=3)
    assert out["stalled_count"] == 1
    assert out["overdue_count"] == 1
    assert out["stalled_items"][0]["streak"] == 3


def test_compute_completion_velocity() -> None:
    snaps = [
        {"date": "W1", "items": [{"id": "1", "text": "A"}, {"id": "2", "text": "B"}]},
        {"date": "W2", "items": [{"id": "1", "text": "A", "status": "done"}, {"id": "2", "text": "B"}]},
        {"date": "W3", "items": [{"id": "2", "text": "B", "status": "done"}]},
    ]
    vel = mod.compute_completion_velocity(snaps)
    assert vel["total_completed"] == 2
    assert vel["total_added"] == 0
    assert vel["trend"] == "shrinking"
    assert vel["avg_completion_rate_pct"] > 50.0


def test_summarize_owner_load() -> None:
    items = [
        {"id": "1", "text": "Task A", "owner": "Alice", "due_date": "2026-05-01"},
        {"id": "2", "text": "Task B", "owner": "Alice", "due_date": "2026-05-20"},
        {"id": "3", "text": "Task C", "owner": "Bob", "status": "done"},
    ]
    load = mod.summarize_owner_load(items, as_of_date="2026-05-06")
    alice = next(r for r in load["owners"] if r["owner"] == "Alice")
    assert alice["open"] == 2
    assert alice["overdue"] == 1


def test_render_followup_brief_markdown_and_json() -> None:
    diff = mod.diff_action_snapshots(
        [{"id": "A1", "text": "Write runbook", "owner": "Alice", "due_date": "2026-05-01"}],
        [{"id": "A1", "text": "Write runbook", "owner": "Alice", "due_date": "2026-05-01"}],
        as_of_date="2026-05-06",
    )
    md = mod.render_followup_brief(diff, fmt="markdown", title="Weekly Sync Follow-Up")
    assert "# Weekly Sync Follow-Up" in md["rendered"]
    assert "## Overdue" in md["rendered"]

    js = mod.render_followup_brief(diff, fmt="json")
    assert json.loads(js["rendered"])["counts"]["overdue"] == 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("diff_action_snapshots", {"previous": [], "current": [], "as_of_date": "bad"})["ok"] is False
    assert mod.handle_tool("detect_overdue_and_stalled", {"snapshots": [], "as_of_date": "2026-05-01"})["ok"] is False
    assert mod.handle_tool("compute_completion_velocity", {"snapshots": [{"items": []}]})["ok"] is False
    assert mod.handle_tool("render_followup_brief", {"diff": {}, "fmt": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "diff_action_snapshots",
        "--args", json.dumps({
            "previous": [{"id": "1", "text": "Check alerts"}],
            "current": [{"id": "1", "text": "Check alerts", "status": "done"}],
        }),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["counts"]["completed"] == 1
