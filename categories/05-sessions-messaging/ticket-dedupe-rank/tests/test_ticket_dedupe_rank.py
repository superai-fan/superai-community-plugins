"""Tests for superai-ticket-dedupe-rank."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_and_exports() -> None:
    manifest_path = Path(__file__).resolve().parent.parent / "superai-plugin.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == PLUGIN_ID == "superai-ticket-dedupe-rank"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/ticket-dedupe-rank")
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_score_ticket_pair_duplicate_vs_distinct() -> None:
    t1 = {
        "id": "T-1",
        "title": "Checkout returns 502 error",
        "body": "Users hit ERR_GATEWAY_502 on payment submit.",
        "component": "billing",
    }
    t2 = {
        "id": "T-2",
        "title": "Payment checkout 502 gateway timeout",
        "body": "Getting ERR_GATEWAY_502 when submitting checkout.",
        "component": "billing",
    }
    t3 = {
        "id": "T-3",
        "title": "Update avatar cropping tooltip",
        "body": "Minor CSS alignment issue in profile settings.",
        "component": "profile",
    }
    dup = handle_tool("score_ticket_pair", {"ticket_a": t1, "ticket_b": t2})["result"]
    assert dup["verdict"] == "duplicate"
    assert "ERR_GATEWAY_502" in dup["shared_error_codes"]
    assert dup["components"]["error_code_boost"] > 0

    dist = handle_tool("score_ticket_pair", {"ticket_a": t1, "ticket_b": t3})["result"]
    assert dist["verdict"] == "distinct"
    assert dist["score"] < 0.30


def test_score_ticket_pair_bilingual_zh_support() -> None:
    t1 = {"id": "ZH-1", "title": "支付页面报错 502", "body": "提交订单时出现 ERR_GATEWAY_502 超时。"}
    t2 = {"id": "ZH-2", "title": "订单支付 502 超时", "body": "结算页面频繁返回 ERR_GATEWAY_502。"}
    res = handle_tool("score_ticket_pair", {"ticket_a": t1, "ticket_b": t2})
    assert res["ok"] is True
    assert res["result"]["verdict"] == "duplicate"
    assert res["result"]["score"] >= 0.55


def test_find_duplicate_tickets_clusters() -> None:
    tickets = [
        {"id": "T1", "title": "Redis connection refused", "body": "Seeing ECONNREFUSED on cache pool"},
        {"id": "T2", "title": "Cache pool ECONNREFUSED", "body": "Redis connection refused across nodes"},
        {"id": "T3", "title": "CSV export missing header", "body": "Downloaded report lacks column names"},
        {"id": "T4", "title": "Exported CSV has no header row", "body": "Report download missing columns"},
    ]
    res = handle_tool("find_duplicate_tickets", {"tickets": tickets, "threshold": 0.45})
    assert res["ok"] is True
    data = res["result"]
    assert data["cluster_count"] == 2
    assert ["T1", "T2"] in data["clusters"]
    assert ["T3", "T4"] in data["clusters"]


def test_detect_incident_bursts() -> None:
    tickets = [
        {"id": "B1", "created_at": "2026-12-26T10:01:00Z", "title": "Login failed", "body": "HTTP 503", "component": "auth"},
        {"id": "B2", "created_at": "2026-12-26T10:04:00Z", "title": "Auth outage", "body": "HTTP 503", "component": "auth"},
        {"id": "B3", "created_at": "2026-12-26T10:09:00Z", "title": "Token service down", "body": "HTTP 503", "component": "auth"},
        {"id": "B4", "created_at": "2026-12-26T10:11:00Z", "title": "SSO timeout", "body": "HTTP 503", "component": "auth"},
        {"id": "B5", "created_at": "2026-12-26T11:30:00Z", "title": "Typo in FAQ", "body": "Broken word", "component": "docs"},
        {"id": "B6", "title": "Missing timestamp ticket", "body": "No ts"},
    ]
    res = handle_tool("detect_incident_bursts", {"tickets": tickets, "window_min": 15, "min_burst_count": 3})
    assert res["ok"] is True
    data = res["result"]
    assert data["burst_count"] == 1
    assert data["skipped_missing_timestamp"] == 1
    burst = data["bursts"][0]
    assert burst["ticket_count"] == 4
    assert "HTTP_503" in burst["dominant_error_codes"]
    assert "auth" in burst["dominant_components"]


def test_plan_queue_merges_picks_canonical_parent() -> None:
    tickets = [
        {"id": "T-late", "created_at": "2026-12-26T10:20:00Z", "severity": "medium", "title": "API 502 error", "body": "ERR_GATEWAY_502 on login"},
        {"id": "T-early", "created_at": "2026-12-26T10:05:00Z", "severity": "high", "title": "Login API 502", "body": "ERR_GATEWAY_502 on login endpoint"},
        {"id": "T-unique", "created_at": "2026-12-26T10:10:00Z", "severity": "low", "title": "Dark mode border contrast", "body": "Button border is faint"},
    ]
    res = handle_tool("plan_queue_merges", {"tickets": tickets, "threshold": 0.50})
    assert res["ok"] is True
    plan = res["result"]
    assert plan["dry_run"] is True
    assert plan["queue_size_before"] == 3
    assert plan["queue_size_after"] == 2
    assert plan["merged_count"] == 1
    merge_actions = [a for a in plan["actions"] if a["action"] == "merge_into"]
    assert len(merge_actions) == 1
    assert merge_actions[0]["target_id"] == "T-early"
    assert merge_actions[0]["ticket_id"] == "T-late"


def test_render_dedupe_report_markdown_and_json() -> None:
    tickets = [
        {"id": "R1", "created_at": "2026-12-26T09:00:00Z", "title": "DB pool exhausted", "body": "PG-08006 timeout", "component": "db"},
        {"id": "R2", "created_at": "2026-12-26T09:03:00Z", "title": "Database pool exhausted", "body": "PG-08006 error", "component": "db"},
        {"id": "R3", "created_at": "2026-12-26T09:07:00Z", "title": "DB connection timeout", "body": "PG-08006", "component": "db"},
    ]
    md = handle_tool("render_dedupe_report", {"tickets": tickets, "format": "markdown"})
    assert md["ok"] is True
    assert "# Ticket Dedupe & Incident Burst Report" in md["result"]["markdown"]
    assert "## Incident Bursts" in md["result"]["markdown"]

    js = handle_tool("render_dedupe_report", {"tickets": tickets, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"
    assert "merge_plan" in js["result"]["report"]


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown_tool", {})["ok"] is False
    assert handle_tool("score_ticket_pair", {"ticket_a": "bad", "ticket_b": {}})["ok"] is False
    assert handle_tool("find_duplicate_tickets", {"tickets": [{"id": "only-one"}]})["ok"] is False
    assert handle_tool("detect_incident_bursts", {"tickets": []})["ok"] is False
    assert handle_tool("render_dedupe_report", {"tickets": [{"id": "a"}, {"id": "b"}], "format": "csv"})["ok"] is False

    rc = main(["--list-tools"])
    assert rc == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    rc2 = main([
        "--tool",
        "score_ticket_pair",
        "--args",
        json.dumps({
            "ticket_a": {"id": "A1", "title": "Gateway timeout", "body": "ERR_TIMEOUT"},
            "ticket_b": {"id": "A2", "title": "Gateway timeout again", "body": "ERR_TIMEOUT"},
        }),
    ])
    assert rc2 == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["result"]["verdict"] == "duplicate"
