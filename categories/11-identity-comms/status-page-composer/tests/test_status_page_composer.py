"""Tests for status-page-composer plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import status_page_composer as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-status-page-composer"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compose_incident_update_lifecycle_and_backward_warning() -> None:
    step1 = mod.compose_incident_update(
        incident_id="INC-101",
        title="Elevated API Latency",
        stage="investigating",
        impact="major",
        message="We are investigating elevated p99 latency.",
        affected_components=["API Gateway"],
        timestamp="2026-12-26T10:00:00Z",
        next_update_minutes=30,
    )
    assert step1["incident"]["next_update_at"] == "2026-12-26T10:30:00Z"
    assert "INC-101" in step1["markdown"]

    step2 = mod.compose_incident_update(
        incident_id="INC-101",
        title="Elevated API Latency",
        stage="resolved",
        impact="major",
        message="Latency returned to baseline after pool resize.",
        affected_components=["API Gateway"],
        timestamp="2026-12-26T10:25:00Z",
        history=step1["incident"]["updates"],
    )
    assert len(step2["incident"]["updates"]) == 2
    assert step2["warnings"] == []

    backward = mod.compose_incident_update(
        incident_id="INC-101",
        title="Elevated API Latency",
        stage="investigating",
        impact="minor",
        message="Investigating recurrence.",
        timestamp="2026-12-26T10:40:00Z",
        history=step2["incident"]["updates"],
    )
    assert any("backward" in w for w in backward["warnings"])


def test_calculate_sla_uptime_budget_and_exhaustion() -> None:
    ok_res = mod.calculate_sla_uptime(downtime_minutes=15, window_days=30, target_sla_pct=99.9)
    assert ok_res["sla_met"] is True
    assert ok_res["error_budget_total_minutes"] == 43.2
    assert ok_res["error_budget_remaining_minutes"] == 28.2
    assert ok_res["budget_health"] == "healthy"
    assert ok_res["achieved_nines"] > 3.0

    bad_res = mod.calculate_sla_uptime(downtime_minutes=60, window_days=30, target_sla_pct=99.9)
    assert bad_res["sla_met"] is False
    assert bad_res["budget_health"] == "exhausted"
    assert bad_res["burn_rate"] > 1.0


def test_calculate_sla_uptime_sums_incidents_list() -> None:
    res = mod.calculate_sla_uptime(
        downtime_minutes=0,
        window_days=30,
        target_sla_pct=99.95,
        incidents=[{"id": "I1", "downtime_minutes": 10}, {"id": "I2", "downtime_minutes": 8}],
    )
    assert res["downtime_minutes"] == 18.0
    assert len(res["incident_breakdown"]) == 2
    assert res["budget_health"] == "critical"


def test_compute_component_health_rollup() -> None:
    comps = [{"name": "API", "group": "Core"}, {"name": "Auth", "group": "Identity"}, "Docs"]
    incs = [
        {"id": "INC-1", "stage": "identified", "impact": "major", "affected_components": ["API"]},
        {"id": "INC-2", "stage": "resolved", "impact": "critical", "affected_components": ["Auth"]},
    ]
    res = mod.compute_component_health(comps, incs)
    assert res["overall_status"] == "partial_outage"
    assert res["active_incident_count"] == 1
    statuses = {c["name"]: c["status"] for c in res["components"]}
    assert statuses["API"] == "partial_outage"
    assert statuses["Auth"] == "operational"
    assert statuses["Docs"] == "operational"


def test_render_status_markdown_with_sla() -> None:
    inc = mod.compose_incident_update(
        "INC-202", "Webhook Delays", "monitoring", "minor", "Backlog clearing.", ["Webhooks"], "2026-12-26T10:00:00Z", 15
    )["incident"]
    sla = mod.calculate_sla_uptime(12, 30, 99.9)
    md = mod.render_status_markdown("Example Cloud Status", ["API", "Webhooks"], [inc], "2026-12-26T10:05:00Z", sla)
    assert md["overall_status"] == "degraded_performance"
    assert "| Webhooks | Core | `degraded_performance` | INC-202 |" in md["content"]
    assert "## SLA Snapshot" in md["content"]


def test_render_status_html_escapes_and_has_no_external_assets() -> None:
    inc = mod.compose_incident_update(
        "INC-XSS", "Alert <unsafe>", "investigating", "critical", "Msg <tag> & quote", ["API"], "2026-12-26T10:00:00Z"
    )["incident"]
    out = mod.render_status_html("Status <Demo>", ["API"], [inc], "2026-12-26T10:01:00Z")
    doc = out["content"]
    assert out["overall_status"] == "major_outage"
    assert "&lt;unsafe&gt;" in doc
    assert "&lt;tag&gt;" in doc
    assert "http://" not in doc and "https://" not in doc
    assert "<script" not in doc.lower()


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("calculate_sla_uptime", {"downtime_minutes": -5})["ok"] is False
    assert mod.handle_tool("compose_incident_update", {"incident_id": "1", "title": "T", "stage": "bad", "impact": "minor", "message": "m"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "calculate_sla_uptime", "--args", json.dumps({"downtime_minutes": 4.32, "window_days": 30, "target_sla_pct": 99.9})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["sla_met"] is True
