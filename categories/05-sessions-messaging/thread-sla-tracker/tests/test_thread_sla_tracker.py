"""Tests for thread-sla-tracker plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import thread_sla_tracker as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-thread-sla-tracker"
    assert manifest["slug"] == "thread-sla-tracker"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_calc_elapsed_minutes_24x7_and_pauses() -> None:
    res = mod.calc_elapsed_minutes(
        "2026-05-04T09:00:00Z",
        "2026-05-04T11:00:00Z",
        pauses=[{"start": "2026-05-04T09:30:00Z", "end": "2026-05-04T10:00:00Z"}],
    )
    assert res["gross_minutes"] == 120.0
    assert res["paused_minutes"] == 30.0
    assert res["elapsed_minutes"] == 90.0


def test_calc_elapsed_minutes_business_hours_skips_weekend() -> None:
    # 2026-05-01 is Friday; 2026-05-04 is Monday
    bh = {"start_hour": 9, "end_hour": 17, "workdays": [0, 1, 2, 3, 4], "holidays": []}
    res = mod.calc_elapsed_minutes("2026-05-01T16:00:00Z", "2026-05-04T10:00:00Z", business_hours=bh)
    assert res["mode"] == "business_hours"
    assert res["elapsed_minutes"] == 120.0


def test_evaluate_thread_sla_met_and_breached() -> None:
    policy = {"first_response_min": 30, "resolution_min": 120}
    met = mod.evaluate_thread_sla(
        {"id": "T1", "created_at": "2026-05-04T09:00:00Z", "first_reply_at": "2026-05-04T09:20:00Z", "resolved_at": "2026-05-04T10:30:00Z"},
        now="2026-05-04T11:00:00Z",
        policy=policy,
    )
    assert met["overall_status"] == "met"

    breached = mod.evaluate_thread_sla(
        {"id": "T2", "created_at": "2026-05-04T09:00:00Z"},
        now="2026-05-04T09:45:00Z",
        policy=policy,
    )
    assert breached["overall_status"] == "breached"
    assert breached["metrics"]["first_response"]["remaining_min"] == -15.0


def test_flag_at_risk_threads_orders_urgency() -> None:
    policy = {"first_response_min": 60}
    threads = [
        {"id": "T-OK", "created_at": "2026-05-04T09:50:00Z"},
        {"id": "T-RISK", "created_at": "2026-05-04T09:05:00Z"},
        {"id": "T-BREACH", "created_at": "2026-05-04T08:30:00Z"},
    ]
    res = mod.flag_at_risk_threads(threads, now="2026-05-04T10:00:00Z", policy=policy, warn_ratio=0.8)
    assert res["breached_count"] == 1
    assert res["at_risk_count"] == 1
    assert [t["thread_id"] for t in res["threads"]] == ["T-BREACH", "T-RISK"]


def test_compute_team_sla_scorecard() -> None:
    policy = {"first_response_min": 30}
    threads = [
        {"id": "T1", "created_at": "2026-05-04T09:00:00Z", "first_reply_at": "2026-05-04T09:10:00Z"},
        {"id": "T2", "created_at": "2026-05-04T09:00:00Z", "first_reply_at": "2026-05-04T09:50:00Z"},
    ]
    sc = mod.compute_team_sla_scorecard(threads, now="2026-05-04T10:00:00Z", policy=policy)
    assert sc["compliance_pct"] == 50.0
    assert sc["avg_first_response_min"] == 30.0


def test_render_sla_report_markdown_and_json() -> None:
    sc = mod.compute_team_sla_scorecard(
        [{"id": "T1", "created_at": "2026-05-04T09:00:00Z", "first_reply_at": "2026-05-04T09:10:00Z"}],
        now="2026-05-04T10:00:00Z",
        policy={"first_response_min": 30},
    )
    md = mod.render_sla_report(sc, fmt="markdown", title="Support SLA")
    assert "# Support SLA" in md["rendered"]
    assert "100.0%" in md["rendered"]

    js = mod.render_sla_report(sc, fmt="json")
    assert json.loads(js["rendered"])["compliance_pct"] == 100.0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("calc_elapsed_minutes", {"start": "2026-05-04T11:00:00Z", "end": "2026-05-04T09:00:00Z"})["ok"] is False
    assert mod.handle_tool("calc_elapsed_minutes", {"start": "bad", "end": "2026-05-04T09:00:00Z"})["ok"] is False
    assert mod.handle_tool("evaluate_thread_sla", {"thread": {"created_at": "2026-05-04T09:00:00Z"}, "now": "2026-05-04T10:00:00Z", "policy": {}, "warn_ratio": 1.2})["ok"] is False
    assert mod.handle_tool("render_sla_report", {"payload": {}, "fmt": "csv"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "calc_elapsed_minutes",
        "--args", json.dumps({"start": "2026-05-04T09:00:00Z", "end": "2026-05-04T10:15:00Z"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["elapsed_minutes"] == 75.0
