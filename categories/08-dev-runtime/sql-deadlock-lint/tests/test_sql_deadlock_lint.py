"""Tests for superai-sql-deadlock-lint."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-sql-deadlock-lint"
    assert data["slug"] == "sql-deadlock-lint"
    assert data["category"] == "开发与运行时"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.lower() for t in tags})
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(data["summary_en"]) <= 280
    assert 8 <= len(data["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_analyze_deadlock_risk_inverted_pair() -> None:
    txs = [
        {"name": "checkout", "sql": "UPDATE orders SET status = 1; UPDATE inventory SET qty = qty - 1;"},
        {"name": "restock", "sql": "UPDATE inventory SET qty = qty + 2; UPDATE orders SET status = 2;"},
    ]
    res = handle_tool("analyze_deadlock_risk", {"transactions": txs})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    assert res["result"]["cycle_count"] == 1
    assert any(f["rule"] == "DL001" for f in res["result"]["findings"])
    assert res["result"]["score"] < 100


def test_analyze_deadlock_risk_three_way_cycle_and_flags() -> None:
    txs = [
        {"name": "t1", "sql": "LOCK TABLE alpha IN EXCLUSIVE MODE; UPDATE beta SET x = 1;"},
        {"name": "t2", "sql": "UPDATE beta SET x = 2; DELETE FROM gamma WHERE id = 1;"},
        {"name": "t3", "sql": "SELECT * FROM gamma FOR UPDATE; UPDATE alpha SET x = 3;"},
        {"name": "t4", "sql": "UPDATE t_a SET x=1; UPDATE t_b SET x=1; UPDATE t_c SET x=1; UPDATE t_d SET x=1;"},
    ]
    res = handle_tool("analyze_deadlock_risk", {"transactions": txs})
    assert res["ok"] is True
    rules = {f["rule"] for f in res["result"]["findings"]}
    assert {"DL002", "DL003", "DL004"}.issubset(rules)


def test_extract_lock_sequences_strips_comments() -> None:
    txs = [
        {
            "name": "order_flow",
            "sql": "-- UPDATE ignored_tbl SET x = 1;\nSELECT id FROM orders WHERE id = 1 FOR UPDATE NOWAIT;\nINSERT INTO audit_log VALUES (1);",
        }
    ]
    res = handle_tool("extract_lock_sequences", {"transactions": txs})
    assert res["ok"] is True
    seq = res["result"]["transactions"][0]
    assert seq["table_order"] == ["orders", "audit_log"]
    assert seq["locks"][0]["nowait"] is True


def test_detect_lock_cycles_clean_order() -> None:
    txs = [
        {"name": "t1", "sql": "UPDATE accounts SET x = 1; UPDATE orders SET x = 1;"},
        {"name": "t2", "sql": "UPDATE accounts SET x = 2; UPDATE orders SET x = 2;"},
    ]
    res = handle_tool("detect_lock_cycles", {"transactions": txs})
    assert res["ok"] is True
    assert res["result"]["cycle_count"] == 0


def test_recommend_canonical_order() -> None:
    txs = [
        {"name": "good", "sql": "UPDATE accounts SET x = 1; UPDATE orders SET x = 1;"},
        {"name": "bad", "sql": "UPDATE orders SET x = 1; UPDATE accounts SET x = 1;"},
    ]
    res = handle_tool("recommend_canonical_order", {"transactions": txs})
    assert res["ok"] is True
    assert res["result"]["canonical_order"] == ["accounts", "orders"]
    assert res["result"]["transactions_needing_reorder"] == 1


def test_render_lock_mermaid() -> None:
    txs = [
        {"name": "t1", "sql": "UPDATE alpha SET x = 1; UPDATE beta SET x = 1;"},
        {"name": "t2", "sql": "UPDATE beta SET x = 1; UPDATE alpha SET x = 1;"},
    ]
    res = handle_tool("render_lock_mermaid", {"transactions": txs})
    assert res["ok"] is True
    assert res["result"]["mermaid"].startswith("flowchart LR")
    assert "-.->" in res["result"]["mermaid"]


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("analyze_deadlock_risk", {"transactions": []})["ok"] is False
    assert handle_tool("analyze_deadlock_risk", {"transactions": [{"name": "", "sql": "UPDATE a SET x=1"}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"transactions": [{"name": "t1", "sql": "UPDATE orders SET status = 1;"}]})
    assert main(["--tool", "analyze_deadlock_risk", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "analyze_deadlock_risk", "--args", "{bad"]) == 1
