"""Tests for sqlite-vec-memory plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import sqlite_vec_memory as mod  # noqa: E402


def test_manifest_valid() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == "superai-sqlite-vec-memory"
    assert manifest["slug"] == "sqlite-vec-memory"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True


def test_upsert_and_hybrid_rrf_search(tmp_path: Path) -> None:
    db = str(tmp_path / "mem.sqlite3")
    r1 = mod.handle_tool(
        "memory_upsert",
        {"id": "m1", "content": "SQLite hybrid search uses RRF ranking", "tags": ["db", "search"], "db_path": db, "now_ts": 100.0},
    )
    r2 = mod.handle_tool(
        "memory_upsert",
        {"id": "m2", "content": "Friday release checklist for mobile UI", "tags": ["release"], "db_path": db, "now_ts": 101.0},
    )
    r3 = mod.handle_tool(
        "memory_upsert",
        {"id": "m3", "content": "Use TF-IDF cosine similarity for vector ranking", "tags": ["search", "ml"], "db_path": db, "now_ts": 102.0},
    )
    assert r1["ok"] and r2["ok"] and r3["ok"]

    res = mod.handle_tool(
        "memory_search",
        {"query": "RRF hybrid SQLite ranking", "top_k": 3, "db_path": db, "now_ts": 110.0},
    )
    assert res["ok"] is True
    hits = res["result"]["hits"]
    assert len(hits) >= 2
    assert hits[0]["id"] == "m1"
    assert hits[0]["scores"]["rrf"] > 0
    assert hits[0]["scores"]["tfidf_cosine"] > 0


def test_bilingual_cjk_search(tmp_path: Path) -> None:
    db = str(tmp_path / "cjk.sqlite3")
    mod.handle_tool("memory_upsert", {"id": "c1", "content": "偏好使用简洁的中文回答代码问题", "tags": ["偏好"], "db_path": db})
    mod.handle_tool("memory_upsert", {"id": "c2", "content": "数据库定期备份策略说明", "tags": ["运维"], "db_path": db})

    res = mod.handle_tool("memory_search", {"query": "中文回答偏好", "db_path": db})
    assert res["ok"] is True
    assert res["result"]["hits"][0]["id"] == "c1"


def test_tag_filtering_any_and_all(tmp_path: Path) -> None:
    db = str(tmp_path / "tags.sqlite3")
    mod.handle_tool("memory_upsert", {"id": "t1", "content": "cache policy notes", "tags": ["backend", "perf"], "db_path": db})
    mod.handle_tool("memory_upsert", {"id": "t2", "content": "cache UI skeleton notes", "tags": ["frontend"], "db_path": db})

    any_res = mod.handle_tool("memory_search", {"query": "cache", "tags": ["backend", "frontend"], "db_path": db})
    assert {h["id"] for h in any_res["result"]["hits"]} == {"t1", "t2"}

    all_res = mod.handle_tool(
        "memory_search",
        {"query": "cache", "tags": ["backend", "perf"], "match_all_tags": True, "db_path": db},
    )
    assert [h["id"] for h in all_res["result"]["hits"]] == ["t1"]


def test_ttl_expiry_and_delete(tmp_path: Path) -> None:
    db = str(tmp_path / "ttl.sqlite3")
    mod.handle_tool("memory_upsert", {"id": "short", "content": "ephemeral note", "ttl_seconds": 10, "db_path": db, "now_ts": 1000.0})
    mod.handle_tool("memory_upsert", {"id": "long", "content": "persistent note", "ttl_seconds": 500, "db_path": db, "now_ts": 1000.0})

    listed = mod.handle_tool("memory_list", {"db_path": db, "now_ts": 1020.0})
    assert listed["ok"] is True
    assert listed["result"]["purged_expired"] == 1
    assert [i["id"] for i in listed["result"]["items"]] == ["long"]

    deleted = mod.handle_tool("memory_delete", {"id": "long", "db_path": db, "now_ts": 1020.0})
    assert deleted["ok"] is True
    assert deleted["result"]["deleted"] == 1


def test_error_handling_and_cli_main(tmp_path: Path, capsys) -> None:
    db = str(tmp_path / "cli.sqlite3")
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("memory_upsert", {"content": "   ", "db_path": db})["ok"] is False
    assert mod.handle_tool("memory_upsert", {"content": "bad ttl", "ttl_seconds": -5, "db_path": db})["ok"] is False
    assert mod.handle_tool("memory_delete", {"db_path": db})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    tools_out = json.loads(capsys.readouterr().out)
    assert tools_out["plugin_id"] == mod.PLUGIN_ID
    assert len(tools_out["tools"]) == 4

    rc = mod.main(["--tool", "memory_upsert", "--args", json.dumps({"id": "cli1", "content": "CLI saved memory", "db_path": db})])
    assert rc == 0
    cli_out = json.loads(capsys.readouterr().out)
    assert cli_out["ok"] is True and cli_out["result"]["id"] == "cli1"

    assert mod.main(["--tool", "memory_search", "--args", "{not-json"]) == 2
