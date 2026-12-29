"""Tests for sla-escalation-eng plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sla_escalation_eng as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sla-escalation-eng"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_sla_deadline_24x7() -> None:
    res = mod.compute_sla_deadline("2026-06-01T10:00:00+00:00", target_minutes=150, mode="24x7")
    assert res["deadline_iso"] == "2026-06-01T12:30:00+00:00"


def test_compute_sla_deadline_business_hours_skips_weekend_and_holiday() -> None:
    # 2026-06-05 is Friday; 2026-06-08 (Mon) marked holiday -> rolls to Tue 2026-06-09
    cal = {"work_days": [0, 1, 2, 3, 4], "start_hour": 9, "end_hour": 17, "holidays": ["2026-06-08"]}
    res = mod.compute_sla_deadline("2026-06-05T16:00:00+00:00", target_minutes=120, mode="business_hours", calendar=cal)
    assert res["deadline_iso"] == "2026-06-09T10:00:00+00:00"


def test_evaluate_ticket_sla_thresholds_and_pause() -> None:
    tk_warn = {"id": "t1", "severity": "p2", "created_at_iso": "2026-06-01T10:00:00+00:00", "paused_minutes": 10}
    ev = mod.evaluate_ticket_sla(tk_warn, target_minutes=100, now_iso="2026-06-01T11:10:00+00:00")
    assert ev["elapsed_minutes"] == 60.0
    assert ev["status"] == "warning"
    assert ev["breached"] is False

    tk_met = {"id": "t2", "severity": "p1", "created_at_iso": "2026-06-01T10:00:00+00:00", "resolved_at_iso": "2026-06-01T10:20:00+00:00"}
    assert mod.evaluate_ticket_sla(tk_met, target_minutes=30, now_iso="2026-06-02T00:00:00+00:00")["status"] == "met"


def test_route_escalations_triggered_and_next() -> None:
    tk = {"id": "t3", "severity": "p1", "created_at_iso": "2026-06-01T10:00:00+00:00"}
    res = mod.route_escalations(tk, target_minutes=100, now_iso="2026-06-01T11:25:00+00:00")
    assert res["active_escalation"]["level"] == "tier_2_critical"
    assert res["next_tier"]["level"] == "tier_3_breach"
    assert res["next_tier"]["minutes_until"] == 15.0


def test_simulate_backlog_compliance_and_triage_order() -> None:
    tickets = [
        {"id": "ok1", "severity": "p3", "created_at_iso": "2026-06-01T11:30:00+00:00"},
        {"id": "br1", "severity": "p1", "created_at_iso": "2026-06-01T10:00:00+00:00"},
        {"id": "met1", "severity": "p2", "created_at_iso": "2026-06-01T10:00:00+00:00", "resolved_at_iso": "2026-06-01T10:30:00+00:00"},
    ]
    policy = {"mode": "24x7", "targets_minutes": {"p1": 30, "p2": 60, "p3": 240}}
    rep = mod.simulate_backlog_compliance(tickets, policy, now_iso="2026-06-01T12:00:00+00:00")
    assert rep["total_tickets"] == 3
    assert rep["breached_count"] == 1
    assert rep["triage_queue"][0]["ticket_id"] == "br1"


def test_audit_sla_policy_bad_and_good() -> None:
    bad = mod.audit_sla_policy({
        "mode": "24x7",
        "targets_minutes": {"p1": 120, "p2": 60},
        "warning_pct": 90,
        "critical_pct": 80,
    })
    assert bad["verdict"] == "fail"
    codes = {f["code"] for f in bad["findings"]}
    assert {"non_monotonic_p1_p2", "invalid_thresholds", "missing_escalation_tiers"}.issubset(codes)

    good = mod.audit_sla_policy({
        "mode": "business_hours",
        "calendar": {"work_days": [0, 1, 2, 3, 4], "start_hour": 9, "end_hour": 17},
        "targets_minutes": {"p1": 30, "p2": 120, "p3": 480},
        "warning_pct": 50,
        "critical_pct": 80,
        "escalation_tiers": [{"pct": 80, "level": "lead", "notify": ["lead"]}],
    })
    assert good["verdict"] == "pass"


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_sla_deadline", {"start_iso": "bad", "target_minutes": 10})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"start_iso": "2026-06-01T10:00:00+00:00", "target_minutes": 60})
    assert mod.main(["--tool", "compute_sla_deadline", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["deadline_iso"] == "2026-06-01T11:00:00+00:00"

    assert mod.main(["--tool", "compute_sla_deadline", "--args", "{bad"]) == 2
