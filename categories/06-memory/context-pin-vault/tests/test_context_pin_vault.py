"""Tests for context-pin-vault plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import context_pin_vault as mod  # noqa: E402


def test_manifest_valid() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-context-pin-vault"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14
    assert manifest["zero_trust_verified"] is True


def test_upsert_replace_and_list(tmp_path: Path) -> None:
    db = str(tmp_path / "pins.sqlite3")
    r1 = mod.handle_tool("pin_upsert", {"scope": "global", "key": "lang", "content": "English", "priority": 700, "db_path": db})
    r2 = mod.handle_tool("pin_upsert", {"scope": "global", "key": "lang", "content": "中文优先", "priority": 900, "required": True, "db_path": db})
    assert r1["ok"] and r2["ok"]
    assert r2["result"]["replaced"] is True
    assert r1["result"]["id"] == r2["result"]["id"]

    listed = mod.handle_tool("pin_list", {"scope": "global", "db_path": db})
    assert listed["result"]["count"] == 1
    assert listed["result"]["pins"][0]["content"] == "中文优先"


def test_project_overrides_global(tmp_path: Path) -> None:
    db = str(tmp_path / "ovr.sqlite3")
    mod.handle_tool("pin_upsert", {"scope": "global", "key": "test_runner", "content": "unittest", "priority": 800, "db_path": db})
    mod.handle_tool("pin_upsert", {"scope": "project", "project_id": "alpha", "key": "test_runner", "content": "pytest -q", "priority": 600, "db_path": db})
    mod.handle_tool("pin_upsert", {"scope": "project", "project_id": "beta", "key": "test_runner", "content": "cargo test", "priority": 600, "db_path": db})

    packed = mod.handle_tool("pin_pack_context", {"project_id": "alpha", "token_budget": 200, "db_path": db})
    assert packed["ok"] is True
    assert "pytest -q" in packed["result"]["context_text"]
    assert "unittest" not in packed["result"]["context_text"]
    assert "cargo test" not in packed["result"]["context_text"]
    assert any(e["reason"] == "overridden_by_project" for e in packed["result"]["excluded"])


def test_priority_required_and_token_budget_packing(tmp_path: Path) -> None:
    db = str(tmp_path / "bud.sqlite3")
    mod.handle_tool("pin_upsert", {"scope": "global", "key": "req_fact", "content": "Must obey safety policy", "priority": 100, "required": True, "db_path": db})
    mod.handle_tool("pin_upsert", {"scope": "global", "key": "high_fact", "content": "Target Python 3.12 stdlib only", "priority": 900, "db_path": db})
    mod.handle_tool("pin_upsert", {"scope": "global", "key": "huge_fact", "content": "Extra background details " * 30, "priority": 500, "db_path": db})

    packed = mod.handle_tool("pin_pack_context", {"token_budget": 45, "header": "### Pins", "db_path": db})
    assert packed["ok"] is True
    res = packed["result"]
    assert res["used_tokens"] <= 45
    assert res["included"][0]["key"] == "req_fact"
    assert res["included"][1]["key"] == "high_fact"
    assert any(e["key"] == "huge_fact" and e["reason"] == "budget_exceeded" for e in res["excluded"])


def test_disabled_and_delete(tmp_path: Path) -> None:
    db = str(tmp_path / "del.sqlite3")
    mod.handle_tool("pin_upsert", {"scope": "global", "key": "old", "content": "Inactive rule", "enabled": False, "db_path": db})
    packed = mod.handle_tool("pin_pack_context", {"token_budget": 100, "db_path": db})
    assert packed["result"]["included_count"] == 0
    assert packed["result"]["excluded"][0]["reason"] == "disabled"

    deleted = mod.handle_tool("pin_delete", {"scope": "global", "key": "old", "db_path": db})
    assert deleted["ok"] is True and deleted["result"]["deleted"] == 1


def test_errors_and_cli_main(tmp_path: Path, capsys) -> None:
    db = str(tmp_path / "cli.sqlite3")
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("pin_upsert", {"scope": "project", "key": "k", "content": "v", "db_path": db})["ok"] is False
    assert mod.handle_tool("pin_upsert", {"key": "k", "content": "v", "priority": 2000, "db_path": db})["ok"] is False
    assert mod.handle_tool("pin_pack_context", {"token_budget": 0, "db_path": db})["ok"] is False
    assert mod.handle_tool("pin_delete", {"db_path": db})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 4

    rc = mod.main(["--tool", "pin_upsert", "--args", json.dumps({"key": "cli", "content": "Ready", "db_path": db})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
