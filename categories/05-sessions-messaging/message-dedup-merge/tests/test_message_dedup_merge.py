"""Tests for message-dedup-merge plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import message_dedup_merge as mod  # noqa: E402


def test_normalize_role_aliases_and_timestamps() -> None:
    res = mod.handle_tool(
        "normalize_messages",
        {
            "default_channel": "WebApp",
            "messages": [
                {"role": "human", "text": "Hello   world!", "timestamp": "2026-12-01T10:00:00Z"},
                {"sender_role": "bot", "content": "Hi there", "created_at": 1796119205},
            ],
        },
    )
    assert res["ok"] is True
    msgs = res["result"]["messages"]
    assert msgs[0]["role"] == "user"
    assert msgs[0]["channel"] == "webapp"
    assert msgs[1]["role"] == "assistant"
    assert msgs[1]["timestamp"].endswith("Z")
    assert len(msgs[0]["simhash"]) == 16


def test_exact_duplicate_detection() -> None:
    res = mod.handle_tool(
        "find_duplicates",
        {
            "messages": [
                {"role": "user", "channel": "web", "content": "Please deploy version 2.0 now."},
                {"role": "user", "channel": "slack-alt", "content": "please deploy version 2.0 now!"},
                {"role": "assistant", "channel": "web", "content": "Please deploy version 2.0 now."},
            ],
            "same_role_only": True,
        },
    )
    assert res["ok"] is True
    assert res["result"]["duplicate_count"] == 1
    assert res["result"]["duplicate_groups"][0]["match_type"] == "exact"


def test_simhash_near_duplicate_and_distance() -> None:
    a = mod.compute_simhash("We should finalize the release checklist for our quarterly platform audit today")
    b = mod.compute_simhash("We should finalize the release checklist for our quarterly platform audit tomorrow")
    assert mod.hamming_distance(a, b) <= 12
    c = mod.compute_simhash("Completely unrelated recipe about baking sourdough bread with rosemary")
    assert mod.hamming_distance(a, c) > 10


def test_dedup_and_merge_chronological_with_provenance() -> None:
    res = mod.handle_tool(
        "dedup_and_merge",
        {
            "threads": [
                {
                    "channel": "web",
                    "messages": [
                        {"role": "user", "timestamp": "2026-12-01T10:05:00Z", "content": "Final update confirmed"},
                        {"role": "user", "timestamp": "2026-12-01T10:00:00Z", "content": "Start migration"},
                    ],
                },
                {
                    "channel": "mobile",
                    "messages": [
                        {"role": "human", "timestamp": "2026-12-01T10:00:02Z", "content": "Start migration!"},
                        {"role": "ai", "timestamp": "2026-12-01T10:02:00Z", "content": "Migration running"},
                    ],
                },
            ],
            "hamming_threshold": 2,
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["input_count"] == 4
    assert data["merged_count"] == 3
    assert data["exact_removed"] == 1
    assert data["messages"][0]["content"] == "Start migration"
    assert data["messages"][0]["channels"] == ["mobile", "web"]
    assert data["messages"][1]["role"] == "assistant"
    assert data["messages"][2]["content"] == "Final update confirmed"


def test_time_window_prevents_far_merge() -> None:
    res = mod.handle_tool(
        "dedup_and_merge",
        {
            "threads": [
                {
                    "channel": "ch1",
                    "messages": [
                        {"role": "user", "timestamp": "2026-12-01T08:00:00Z", "content": "Status check"},
                        {"role": "user", "timestamp": "2026-12-01T12:00:00Z", "content": "Status check"},
                    ],
                }
            ],
            "time_window_seconds": 60,
        },
    )
    assert res["ok"] is True
    assert res["result"]["merged_count"] == 2


def test_errors_and_cli() -> None:
    assert mod.handle_tool("normalize_messages", {"messages": "bad"})["ok"] is False
    assert mod.handle_tool("find_duplicates", {"messages": [], "hamming_threshold": 99})["ok"] is False
    assert mod.handle_tool("dedup_and_merge", {"threads": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    assert mod.main(["--tool", "normalize_messages", "--args", json.dumps({"messages": [{"role": "user", "content": "hi"}]})]) == 0


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == "superai-message-dedup-merge"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
