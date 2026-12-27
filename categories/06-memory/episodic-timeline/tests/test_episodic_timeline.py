"""Tests for episodic-timeline plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import episodic_timeline as mod  # noqa: E402


def test_manifest_valid() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-episodic-timeline"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14
    assert manifest["zero_trust_verified"] is True


def test_record_and_temporal_search(tmp_path: Path) -> None:
    db = str(tmp_path / "ep.sqlite3")
    entries = [
        {"id": "e1", "title": "Init", "content": "Bootstrapped repo", "timestamp": "2026-12-14T10:00:00Z", "importance": 3, "tags": ["setup"]},
        {"id": "e2", "title": "Release Alpha", "content": "Shipped memory store", "timestamp": "2026-12-15T12:00:00Z", "importance": 5, "tags": ["release", "memory"]},
        {"id": "e3", "title": "Retro", "content": "Reviewed latency metrics", "timestamp": "2026-12-22T09:00:00Z", "importance": 4, "tags": ["ops"]},
    ]
    for e in entries:
        assert mod.handle_tool("episode_record", {**e, "db_path": db})["ok"] is True

    win = mod.handle_tool(
        "episode_search",
        {"start_time": "2026-12-14T00:00:00Z", "end_time": "2026-12-16T00:00:00Z", "order": "desc", "db_path": db},
    )
    assert win["ok"] is True
    assert [x["id"] for x in win["result"]["episodes"]] == ["e2", "e1"]


def test_query_tag_and_importance_filters(tmp_path: Path) -> None:
    db = str(tmp_path / "flt.sqlite3")
    mod.handle_tool("episode_record", {"id": "a", "title": "Cache Tuning", "content": "Reduced p99 latency", "importance": 4, "tags": ["perf"], "entities": ["Redis"], "db_path": db})
    mod.handle_tool("episode_record", {"id": "b", "title": "Minor typo", "content": "Fixed README typo", "importance": 1, "tags": ["docs"], "db_path": db})

    res = mod.handle_tool("episode_search", {"query": "latency", "tags": ["perf"], "min_importance": 3, "db_path": db})
    assert res["ok"] is True
    assert [x["id"] for x in res["result"]["episodes"]] == ["a"]


def test_daily_rollup_summary(tmp_path: Path) -> None:
    db = str(tmp_path / "daily.sqlite3")
    mod.handle_tool("episode_record", {"id": "d1", "title": "Standup", "content": "Synced tasks", "timestamp": "2026-12-15T09:00:00Z", "importance": 2, "tags": ["team"], "db_path": db})
    mod.handle_tool("episode_record", {"id": "d2", "title": "Launch", "content": "Went live", "timestamp": "2026-12-15T18:00:00Z", "importance": 5, "tags": ["release", "team"], "entities": ["API"], "db_path": db})
    mod.handle_tool("episode_record", {"id": "d3", "title": "Monitor", "content": "No alerts", "timestamp": "2026-12-16T08:00:00Z", "importance": 3, "tags": ["ops"], "db_path": db})

    res = mod.handle_tool("episode_rollup", {"granularity": "daily", "top_n": 2, "db_path": db})
    assert res["ok"] is True
    assert res["result"]["period_count"] == 2
    day1 = res["result"]["rollups"][0]
    assert day1["period"] == "2026-12-15"
    assert day1["count"] == 2
    assert day1["max_importance"] == 5
    assert day1["highlights"][0]["id"] == "d2"
    assert day1["top_tags"][0] == "team"
    assert "## 2026-12-15" in res["result"]["markdown"]


def test_weekly_rollup_summary(tmp_path: Path) -> None:
    db = str(tmp_path / "weekly.sqlite3")
    mod.handle_tool("episode_record", {"id": "w1", "title": "Task A", "content": "Week 51 item", "timestamp": "2026-12-15T10:00:00Z", "importance": 4, "db_path": db})
    mod.handle_tool("episode_record", {"id": "w2", "title": "Task B", "content": "Week 51 item 2", "timestamp": "2026-12-17T10:00:00Z", "importance": 2, "db_path": db})
    mod.handle_tool("episode_record", {"id": "w3", "title": "Task C", "content": "Week 52 item", "timestamp": "2026-12-22T10:00:00Z", "importance": 5, "db_path": db})

    res = mod.handle_tool("episode_rollup", {"granularity": "weekly", "db_path": db})
    assert res["ok"] is True
    periods = [r["period"] for r in res["result"]["rollups"]]
    assert periods == ["2026-W51", "2026-W52"]
    assert res["result"]["rollups"][0]["count"] == 2


def test_errors_and_cli_main(tmp_path: Path, capsys) -> None:
    db = str(tmp_path / "cli.sqlite3")
    assert mod.handle_tool("bad_tool", {})["ok"] is False
    assert mod.handle_tool("episode_record", {"title": "", "content": "x", "db_path": db})["ok"] is False
    assert mod.handle_tool("episode_record", {"title": "t", "content": "c", "importance": 9, "db_path": db})["ok"] is False
    assert mod.handle_tool("episode_rollup", {"granularity": "yearly", "db_path": db})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 3

    rc = mod.main(["--tool", "episode_record", "--args", json.dumps({"title": "CLI Event", "content": "Saved", "db_path": db})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
