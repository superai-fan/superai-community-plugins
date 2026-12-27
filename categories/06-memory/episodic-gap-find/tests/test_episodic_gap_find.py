"""Tests for episodic-gap-find plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import episodic_gap_find as mod

EPISODES = [
    {"id": "e1", "timestamp": "2026-12-01T09:00:00Z", "who": "alice", "what": "deploy memory index service", "where": "staging", "outcome": "ok", "tags": ["deploy", "legacy"]},
    {"id": "e2", "timestamp": "2026-12-01T09:20:00Z", "who": "alice", "what": "deploy memory index service", "where": "staging", "outcome": "ok", "tags": ["deploy", "legacy"]},
    {"id": "e3", "timestamp": "2026-12-01T10:00:00Z", "who": "bob", "what": "verify recall latency", "where": "staging", "outcome": "pass", "tags": ["search"]},
    {"id": "e4", "timestamp": "2026-12-04T10:00:00Z", "who": "alice", "what": "add pruning policy", "tags": ["lifecycle", "search"]},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-episodic-gap-find"
    assert manifest["slug"] == "episodic-gap-find"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_detect_gaps_finds_silent_interval() -> None:
    res = mod.detect_gaps(EPISODES, gap_hours=24.0)
    assert res["gap_count"] == 1
    assert res["gaps"][0]["after_id"] == "e3"
    assert res["gaps"][0]["before_id"] == "e4"
    assert res["gaps"][0]["gap_hours"] == 72.0


def test_find_burst_duplicates() -> None:
    res = mod.find_burst_duplicates(EPISODES, window_minutes=60.0, min_similarity=0.7)
    assert res["duplicate_pair_count"] == 1
    assert res["duplicates"][0]["pair"] == ["e1", "e2"]


def test_audit_context_missing_fields() -> None:
    res = mod.audit_context(EPISODES)
    assert res["complete_episode_count"] == 3
    assert res["incomplete_episode_count"] == 1
    assert res["incomplete_episodes"][0]["id"] == "e4"
    assert set(res["incomplete_episodes"][0]["missing_fields"]) == {"where", "outcome"}


def test_analyze_tag_drift() -> None:
    drift = mod.analyze_tag_drift(EPISODES, min_delta=0.2)
    emerging = {t["tag"] for t in drift["emerging_tags"]}
    fading = {t["tag"] for t in drift["fading_tags"]}
    assert "search" in emerging
    assert "legacy" in fading


def test_suggest_consolidation_windows() -> None:
    res = mod.suggest_consolidation(EPISODES, window_hours=2.0, min_episodes=3)
    assert res["window_count"] == 1
    assert res["windows"][0]["episode_ids"] == ["e1", "e2", "e3"]


def test_cjk_episode_duplicates() -> None:
    zh = [
        {"id": "z1", "timestamp": "2026-12-10T08:00:00Z", "what": "完成记忆检索索引构建"},
        {"id": "z2", "timestamp": "2026-12-10T08:15:00Z", "what": "完成记忆检索索引构建"},
    ]
    res = mod.find_burst_duplicates(zh, window_minutes=30.0, min_similarity=0.8)
    assert res["duplicate_pair_count"] == 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("detect_gaps", {"episodes": EPISODES, "gap_hours": 0})["ok"] is False
    assert mod.handle_tool("suggest_consolidation", {"episodes": EPISODES, "min_episodes": 1})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "detect_gaps", "--args", json.dumps({"episodes": EPISODES, "gap_hours": 24})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["gap_count"] == 1
