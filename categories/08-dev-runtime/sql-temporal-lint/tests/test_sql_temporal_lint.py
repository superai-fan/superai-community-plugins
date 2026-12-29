"""Tests for superai-sql-temporal-lint."""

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
    assert data["id"] == PLUGIN_ID == "superai-sql-temporal-lint"
    assert data["slug"] == "sql-temporal-lint"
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


def test_lint_temporal_sql_detects_all_rules() -> None:
    sql = (
        "SELECT * FROM events "
        "WHERE created_at BETWEEN '2026-01-01 00:00:00' AND '2026-01-31 23:59:59' "
        "AND created_at < LOCALTIMESTAMP - INTERVAL '24 hours' "
        "AND DATE(updated_at) = '2026-01-01';"
    )
    res = handle_tool("lint_temporal_sql", {"sql": sql})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"TM001", "TM002", "TM003", "TM004", "TM006"}.issubset(rules)


def test_lint_temporal_sql_clean_half_open() -> None:
    sql = "SELECT id FROM events WHERE created_at >= '2026-01-01' AND created_at < '2026-02-01';"
    res = handle_tool("lint_temporal_sql", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_audit_temporal_batch_ranking() -> None:
    queries = [
        {"name": "clean", "sql": "SELECT id FROM events WHERE created_at >= '2026-01-01';"},
        {"name": "risky", "sql": "SELECT id FROM events WHERE created_at BETWEEN '2026-01-01' AND '2026-01-31 23:59:59';"},
    ]
    res = handle_tool("audit_temporal_batch", {"queries": queries})
    assert res["ok"] is True
    assert res["result"]["ranked_queries"][0]["name"] == "risky"


def test_validate_scd2_ranges_detects_overlap_gap_inversion() -> None:
    rows = [
        {"entity_id": "u1", "valid_from": "2026-01-01", "valid_to": "2026-02-01"},
        {"entity_id": "u1", "valid_from": "2026-01-20", "valid_to": "2026-03-01"},
        {"entity_id": "u2", "valid_from": "2026-01-01", "valid_to": "2026-01-10"},
        {"entity_id": "u2", "valid_from": "2026-01-15", "valid_to": "2026-02-01"},
        {"entity_id": "u3", "valid_from": "2026-03-01", "valid_to": "2026-02-01"},
    ]
    res = handle_tool("validate_scd2_ranges", {"rows": rows, "flag_gaps": True})
    assert res["ok"] is True
    assert res["result"]["valid"] is False
    assert res["result"]["overlap_count"] == 1
    assert res["result"]["gap_count"] == 1
    assert res["result"]["inversion_count"] == 1


def test_rewrite_half_open() -> None:
    sql = "SELECT id FROM orders WHERE ts BETWEEN '2026-01-01' AND '2026-02-01';"
    res = handle_tool("rewrite_half_open", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["rewrite_count"] == 1
    assert "ts >= '2026-01-01' AND ts < '2026-02-01'" in res["result"]["rewritten_sql"]


def test_score_temporal_hygiene() -> None:
    r_ok = handle_tool("score_temporal_hygiene", {"sql": "SELECT 1;"})
    assert r_ok["result"]["grade"] == "A"
    r_bad = handle_tool("score_temporal_hygiene", {"sql": "SELECT * FROM t WHERE ts BETWEEN '2026-01-01' AND '2026-01-31 23:59:59' AND DATE(ts) = '2026-01-01' AND ts < LOCALTIMESTAMP;"})
    assert r_bad["result"]["grade"] in {"C", "D"}


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("lint_temporal_sql", {"sql": "   "})["ok"] is False
    assert handle_tool("validate_scd2_ranges", {"rows": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"sql": "SELECT id FROM t WHERE ts >= '2026-01-01';"})
    assert main(["--tool", "lint_temporal_sql", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "lint_temporal_sql", "--args", "{bad"]) == 1
