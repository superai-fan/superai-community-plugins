"""Tests for thread-action-miner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import thread_action_miner as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-thread-action-miner"
    assert manifest["slug"] == "thread-action-miner"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"].endswith("/plugins/thread-action-miner")
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_mine_thread_items_bilingual_extracts_all_categories() -> None:
    transcript = (
        "[10:00] Alice: Bob will update the migration guide by next Friday.\n"
        "[10:02] Bob: Agreed, we will adopt the v2 webhook schema.\n"
        "[10:03] Carol: We are blocked by the staging certificate renewal.\n"
        "[10:04] Dave: Should we keep legacy v1 endpoints for one more sprint?\n"
        "[10:05] 张三: 请李四明天完成接口联调。\n"
        "[10:06] 李四: 我会今天跟进回归测试，紧急处理。\n"
    )
    res = mod.mine_thread_items(transcript, reference_date="2026-05-04")
    assert res["counts"]["actions"] >= 3
    assert res["counts"]["decisions"] == 1
    assert res["counts"]["blockers"] == 1
    assert res["counts"]["open_questions"] == 1
    assert any(a["owner"] == "Bob" and a["due_date"] == "2026-05-15" for a in res["action_items"])
    assert any(a["owner"] == "李四" and a["due_date"] == "2026-05-05" for a in res["action_items"])
    assert any(a["owner"] == "李四" and a["priority"] == "high" for a in res["action_items"])


def test_normalize_due_date_en_and_zh() -> None:
    ref = "2026-05-04"  # Monday
    assert mod.normalize_due_date("tomorrow", ref)["due_date"] == "2026-05-05"
    assert mod.normalize_due_date("day after tomorrow", ref)["due_date"] == "2026-05-06"
    assert mod.normalize_due_date("next Wednesday", ref)["due_date"] == "2026-05-13"
    assert mod.normalize_due_date("EOW", ref)["due_date"] == "2026-05-08"
    assert mod.normalize_due_date("EOM", ref)["due_date"] == "2026-05-31"
    assert mod.normalize_due_date("in 3 days", ref)["due_date"] == "2026-05-07"
    assert mod.normalize_due_date("下周五", ref)["due_date"] == "2026-05-15"
    assert mod.normalize_due_date("2个工作日后", ref)["due_date"] == "2026-05-06"
    assert mod.normalize_due_date("2026-06-01", ref)["due_date"] == "2026-06-01"
    assert mod.normalize_due_date("5月12日", ref)["due_date"] == "2026-05-12"
    assert mod.normalize_due_date("someday", ref)["due_date"] is None


def test_find_unassigned_actions_flags_risks() -> None:
    transcript = (
        "Alice: Need to prepare the release checklist ASAP.\n"
        "Alice: Bob will run the smoke tests by 2026-05-10.\n"
    )
    out = mod.find_unassigned_actions(transcript, reference_date="2026-05-04")
    assert out["unassigned_count"] == 1
    item = out["items"][0]
    assert "missing_owner" in item["risk_flags"]
    assert "high_priority_unassigned" in item["risk_flags"]
    assert item["suggested_owner"] == "Alice"


def test_deduplicate_actions_merges_overlapping_items() -> None:
    actions = [
        {"id": "ACT-1", "text": "Update API documentation for billing endpoint", "owner": None, "due_date": None, "confidence": 0.5, "line": 1},
        {"id": "ACT-2", "text": "Update API documentation for billing endpoint!", "owner": "Bob", "due_date": "2026-05-10", "confidence": 0.85, "line": 5},
        {"id": "ACT-3", "text": "Fix database connection pooling issue", "owner": "Carol", "due_date": None, "confidence": 0.8, "line": 9},
    ]
    out = mod.deduplicate_actions(actions, similarity_threshold=0.7)
    assert out["duplicates_removed"] == 1
    assert out["output_count"] == 2
    billing = next(a for a in out["actions"] if "billing" in a["text"])
    assert billing["owner"] == "Bob"
    assert billing["due_date"] == "2026-05-10"
    assert billing["merged_count"] == 2


def test_render_checklist_markdown_and_json() -> None:
    transcript = (
        "Alice: Bob will draft the rollout plan by tomorrow.\n"
        "Bob: Decided to keep feature flag enabled at 10%.\n"
        "Carol: Waiting on security sign-off.\n"
    )
    md = mod.render_checklist(transcript=transcript, fmt="markdown", reference_date="2026-05-04", title="Sprint Sync")
    assert md["format"] == "markdown"
    assert "# Sprint Sync" in md["rendered"]
    assert "- [ ]" in md["rendered"]
    assert "@Bob" in md["rendered"]
    assert "## Decisions" in md["rendered"]
    assert "## Blockers" in md["rendered"]

    js = mod.render_checklist(transcript=transcript, fmt="json", reference_date="2026-05-04")
    parsed = json.loads(js["rendered"])
    assert parsed["counts"]["actions"] >= 1
    assert len(parsed["decisions"]) == 1


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("mine_thread_items", {"transcript": "   "})["ok"] is False
    assert mod.handle_tool("mine_thread_items", {"transcript": "Alice: hi", "reference_date": "not-a-date"})["ok"] is False
    assert mod.handle_tool("normalize_due_date", {"phrase": "", "reference_date": "2026-05-04"})["ok"] is False
    assert mod.handle_tool("render_checklist", {"fmt": "xml"})["ok"] is False
    assert mod.handle_tool("render_checklist", {})["ok"] is False
    assert mod.handle_tool("deduplicate_actions", {"actions": [], "similarity_threshold": 2.0})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "normalize_due_date",
        "--args", json.dumps({"phrase": "tomorrow", "reference_date": "2026-05-04"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "normalize_due_date"
    assert out["result"]["due_date"] == "2026-05-05"

    assert mod.main(["--tool", "normalize_due_date", "--args", "{bad-json"]) == 2
