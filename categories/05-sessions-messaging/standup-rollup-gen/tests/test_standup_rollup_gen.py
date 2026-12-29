"""Tests for standup-rollup-gen plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import standup_rollup_gen as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-standup-rollup-gen"
    assert manifest["slug"] == "standup-rollup-gen"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_parse_standup_updates_bilingual() -> None:
    updates = [
        {"author": "Alice", "content": "Yesterday: Merged webhook PR.\nToday: Deploy to staging.\nBlockers: Waiting on @security sign-off."},
        {"author": "Bob", "content": "昨日：完成数据库索引测试。\n今日：上线灰度环境。\n阻塞：无"},
    ]
    res = mod.parse_standup_updates(updates)
    assert res["contributor_count"] == 2
    assert res["blocker_count"] == 1
    assert res["blockers"][0]["author"] == "Alice"
    assert res["contributors"][1]["yesterday"] == ["完成数据库索引测试。"]


def test_age_carried_blockers_tracks_stale_days() -> None:
    snaps = [
        {"date": "2026-05-04", "blockers": [{"author": "Alice", "text": "Waiting for staging certificate renewal"}]},
        {"date": "2026-05-05", "blockers": [{"author": "Alice", "text": "Still waiting for staging certificate renewal"}]},
        {"date": "2026-05-06", "blockers": [{"author": "Alice", "text": "Waiting for staging certificate renewal"}]},
    ]
    res = mod.age_carried_blockers(snaps, stale_days=2, similarity_threshold=0.55)
    assert res["stale_blocker_count"] == 1
    assert res["stale_blockers"][0]["age_days"] == 3
    assert res["stale_blockers"][0]["first_seen"] == "2026-05-04"


def test_detect_cross_team_deps() -> None:
    updates = [
        {"author": "Alice", "content": "Blockers: Waiting on @infra for load balancer TLS."},
        {"author": "张三", "content": "阻塞：依赖法务审批合同模板。"},
    ]
    deps = mod.detect_cross_team_deps(updates)
    assert deps["dependency_count"] >= 3
    assert "infra" in deps["mentioned_teams"]


def test_check_missing_updates() -> None:
    chk = mod.check_missing_updates(["Alice", "Bob", "Carol"], ["alice", "Carol"])
    assert chk["missing_count"] == 1
    assert chk["missing_members"] == ["Bob"]
    assert chk["participation_pct"] == 66.7


def test_render_standup_rollup_markdown_and_json() -> None:
    parsed = mod.parse_standup_updates([{"author": "Alice", "content": "Today: Finish audit.\nBlockers: Blocked by @ops."}])
    md = mod.render_standup_rollup(parsed, title="Core Sync", expected_roster=["Alice", "Bob"], fmt="markdown")
    assert "# Core Sync" in md["rendered"]
    assert "**Missing**: Bob" in md["rendered"]
    assert "## Active Blockers" in md["rendered"]

    js = mod.render_standup_rollup(parsed, fmt="json")
    assert json.loads(js["rendered"])["contributor_count"] == 1


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("parse_standup_updates", {"updates": []})["ok"] is False
    assert mod.handle_tool("age_carried_blockers", {"snapshots": [], "stale_days": 2})["ok"] is False
    assert mod.handle_tool("age_carried_blockers", {"snapshots": [{"date": "d", "blockers": []}], "stale_days": 1})["ok"] is False
    assert mod.handle_tool("render_standup_rollup", {"parsed": {}, "fmt": "csv"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "check_missing_updates",
        "--args", json.dumps({"expected_roster": ["Alice", "Bob"], "submitted_authors": ["Alice"]}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["missing_members"] == ["Bob"]
