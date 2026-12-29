"""Tests for sql-window-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sql_window_lint as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sql-window-lint"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_windows_extracts_clauses() -> None:
    sql = "SELECT SUM(amt) OVER (PARTITION BY acct ORDER BY ts ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) FROM ledger;"
    out = mod.handle_tool("parse_windows", {"sql": sql})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    w = out["result"]["windows"][0]
    assert w["function"] == "SUM"
    assert w["partition_by"] == ["acct"]
    assert w["order_by"] == ["ts"]
    assert w["frame_type"] == "ROWS"


def test_lint_windows_flags_missing_order_range_and_last_value() -> None:
    sql = (
        "SELECT ROW_NUMBER() OVER (), "
        "SUM(x) OVER (PARTITION BY k ORDER BY ts), "
        "LAST_VALUE(x) OVER (PARTITION BY k ORDER BY ts) "
        "FROM events;"
    )
    out = mod.handle_tool("lint_windows", {"sql": sql})
    assert out["ok"] is True
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"WN001", "WN002", "WN003", "WN005"}.issubset(codes)


def test_clean_window_gets_grade_a() -> None:
    sql = (
        "SELECT SUM(amt) OVER (PARTITION BY acct ORDER BY ts ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) "
        "FROM ledger;"
    )
    out = mod.handle_tool("lint_windows", {"sql": sql})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_suggest_indexes_aligned_to_partition_and_order() -> None:
    sql = "SELECT ROW_NUMBER() OVER (PARTITION BY tenant_id ORDER BY created_at DESC) FROM orders;"
    out = mod.handle_tool("suggest_indexes", {"sql": sql})
    assert out["ok"] is True
    sug = out["result"]["suggestions"][0]
    assert sug["columns"] == ["tenant_id", "created_at"]
    assert "ON orders (tenant_id, created_at)" in sug["ddl"]


def test_detect_redundant_sorts() -> None:
    sql = (
        "SELECT SUM(a) OVER (PARTITION BY k ORDER BY x), "
        "AVG(b) OVER (PARTITION BY k ORDER BY y) FROM tbl;"
    )
    out = mod.handle_tool("detect_redundant_sorts", {"sql": sql})
    assert out["ok"] is True
    assert out["result"]["distinct_sorts"] == 2
    assert out["result"]["extra_sorts"] == 1


def test_explain_rule_and_errors() -> None:
    assert mod.handle_tool("explain_rule", {})["result"]["count"] == 6
    assert mod.handle_tool("explain_rule", {"code": "wn002"})["ok"] is True
    assert mod.handle_tool("explain_rule", {"code": "WN999"})["ok"] is False
    assert mod.handle_tool("parse_windows", {"sql": ""})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    sql = "SELECT ROW_NUMBER() OVER (ORDER BY id) FROM t;"
    assert mod.main(["--tool", "suggest_indexes", "--args", json.dumps({"sql": sql})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["suggestion_count"] == 1
