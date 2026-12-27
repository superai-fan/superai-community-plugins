"""Tests for cross-chat-search plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cross_chat_search as mod  # noqa: E402


def _sample_sessions() -> list[dict]:
    return [
        {
            "id": "s-ops",
            "title": "Release Operations",
            "tags": ["ops", "release"],
            "date": "2026-12-01",
            "messages": [
                {"role": "user", "timestamp": "2026-12-01T09:00:00Z", "content": "Prepare rollback checklist before deployment."},
                {"role": "assistant", "timestamp": "2026-12-01T09:02:00Z", "content": "Rollback checklist verified with canary gates and health checks."},
            ],
        },
        {
            "id": "s-zh",
            "title": "架构讨论",
            "tags": ["design", "zh"],
            "date": "2026-12-10",
            "messages": [
                {"role": "user", "timestamp": "2026-12-10T10:00:00Z", "content": "我们需要优化长对话检索速度和缓存命中率。"},
                {"role": "assistant", "timestamp": "2026-12-10T10:05:00Z", "content": "建议采用倒排索引与 BM25 排序算法来提升相关性。"},
            ],
        },
    ]


def test_bm25_search_ranking_and_highlight() -> None:
    res = mod.handle_tool(
        "search_sessions",
        {"query": "rollback checklist", "sessions": _sample_sessions(), "highlight_tag": "**"},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["total_matches"] == 2
    assert data["results"][0]["session_id"] == "s-ops"
    assert "**rollback**" in data["results"][0]["snippet"].lower()


def test_bilingual_cjk_search() -> None:
    res = mod.handle_tool("search_sessions", {"query": "倒排索引", "sessions": _sample_sessions()})
    assert res["ok"] is True
    assert res["result"]["total_matches"] >= 1
    assert res["result"]["results"][0]["session_id"] == "s-zh"


def test_role_tag_and_date_filters() -> None:
    res = mod.handle_tool(
        "search_sessions",
        {
            "query": "rollback",
            "sessions": _sample_sessions(),
            "roles": ["assistant"],
            "tags": ["ops"],
            "date_from": "2026-12-01",
            "date_to": "2026-12-05",
        },
    )
    assert res["ok"] is True
    assert res["result"]["total_matches"] == 1
    assert res["result"]["results"][0]["role"] == "assistant"


def test_get_session_context() -> None:
    res = mod.handle_tool(
        "get_session_context",
        {"sessions": _sample_sessions(), "session_id": "s-zh", "message_index": 0, "window": 1},
    )
    assert res["ok"] is True
    assert len(res["result"]["messages"]) == 2
    assert res["result"]["start_index"] == 0
    assert res["result"]["end_index"] == 1


def test_build_index_stats() -> None:
    res = mod.handle_tool("build_index_stats", {"sessions": _sample_sessions(), "top_terms": 5})
    assert res["ok"] is True
    data = res["result"]
    assert data["session_count"] == 2
    assert data["message_count"] == 4
    assert data["date_range"] == {"min": "2026-12-01", "max": "2026-12-10"}
    assert len(data["top_terms"]) == 5


def test_errors_and_cli() -> None:
    assert mod.handle_tool("search_sessions", {"query": "", "sessions": []})["ok"] is False
    assert mod.handle_tool("get_session_context", {"sessions": _sample_sessions(), "session_id": "missing", "message_index": 0})["ok"] is False
    assert mod.handle_tool("bad_tool", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    assert mod.main(["--tool", "build_index_stats", "--args", json.dumps({"sessions": _sample_sessions()})]) == 0


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == "superai-cross-chat-search"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True
