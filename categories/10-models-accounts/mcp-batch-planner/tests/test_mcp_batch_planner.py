"""Tests for mcp-batch-planner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import mcp_batch_planner as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-mcp-batch-planner"
    assert manifest["slug"] == "mcp-batch-planner"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/mcp-batch-planner"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_plan_execution_waves_parallel_reads_and_serial_writes() -> None:
    calls = [
        {"id": "r1", "tool": "read_file", "resources": ["a.py"], "est_ms": 100},
        {"id": "r2", "tool": "read_file", "resources": ["b.py"], "est_ms": 100},
        {"id": "w1", "tool": "write_file", "resources": ["a.py"], "est_ms": 150},
        {"id": "r3", "tool": "read_file", "resources": ["a.py"], "est_ms": 50},
    ]
    plan = mod.plan_execution_waves(calls)
    assert plan["wave_count"] == 3
    assert plan["waves"][0]["call_ids"] == ["r1", "r2"]
    assert plan["waves"][1]["call_ids"] == ["w1"]
    assert plan["waves"][2]["call_ids"] == ["r3"]
    assert plan["estimated_speedup"] > 1.0


def test_detect_conflicts_types() -> None:
    calls = [
        {"id": "a", "tool": "write_file", "resources": ["cfg.json"]},
        {"id": "b", "tool": "edit_file", "resources": ["cfg.json"]},
        {"id": "c", "tool": "read_file", "resources": ["cfg.json"]},
    ]
    res = mod.detect_conflicts(calls)
    kinds = {c["conflict_type"] for c in res["conflicts"]}
    assert "write_write" in kinds
    assert "read_after_write" in kinds


def test_classify_call_access_and_wildcard() -> None:
    calls = [
        {"id": "1", "tool": "list_files", "resources": ["src/*"]},
        {"id": "2", "tool": "delete_file", "resources": ["src/old.py"]},
    ]
    cls = mod.classify_call_access(calls)
    assert cls["read_count"] == 1
    assert cls["write_count"] == 1
    conf = mod.detect_conflicts(calls)
    assert conf["conflict_count"] == 1


def test_max_concurrency_splits_waves() -> None:
    calls = [{"id": f"r{i}", "tool": "read_file", "resources": [f"f{i}"], "est_ms": 100} for i in range(5)]
    plan = mod.plan_execution_waves(calls, max_concurrency=2)
    assert plan["wave_count"] == 3
    assert plan["waves"][0]["concurrency"] == 2


def test_validate_dag_cycle_detection() -> None:
    cyclic = [
        {"id": "a", "tool": "read_file", "depends_on": ["b"]},
        {"id": "b", "tool": "read_file", "depends_on": ["a"]},
    ]
    res = mod.validate_dag(cyclic)
    assert res["valid"] is False
    assert len(res["cycles"]) == 1


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("classify_call_access", {"calls": [{"id": "1", "tool": "get_item"}]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("plan_execution_waves", {"calls": [], "max_concurrency": 1})["ok"] is False
    assert mod.handle_tool("plan_execution_waves", {"calls": [{"id": "1", "tool": "get_x"}], "max_concurrency": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"calls": [{"id": "1", "tool": "read_file", "resources": ["a"]}, {"id": "2", "tool": "read_file", "resources": ["b"]}]})
    assert mod.main(["--tool", "plan_execution_waves", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["wave_count"] == 1
