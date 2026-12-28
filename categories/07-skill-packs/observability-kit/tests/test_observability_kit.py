"""Tests for observability-kit."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-observability-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: observability-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_metric_cardinality_detects_unbounded_and_budget() -> None:
    res = handle_tool("audit_metric_cardinality", {
        "metrics": [
            {
                "name": "http_duration_ms",
                "type": "histogram",
                "labels": [
                    {"name": "route", "distinct_values": 25},
                    {"name": "user_id", "distinct_values": 2000},
                ],
                "buckets": 10,
            }
        ],
        "series_budget": 100000,
    })
    assert res["ok"] is True
    data = res["result"]
    assert data["status"] == "BLOCKED"
    assert data["total_estimated_series"] == 25 * 2000 * 13
    assert any("user_id" in b for b in data["blockers"])


def test_audit_metric_cardinality_clean() -> None:
    res = handle_tool("audit_metric_cardinality", {
        "metrics": [
            {
                "name": "orders_processed_total",
                "type": "counter",
                "labels": [
                    {"name": "region", "distinct_values": 4},
                    {"name": "status_class", "distinct_values": 5},
                ],
            }
        ],
        "series_budget": 5000,
    })
    assert res["ok"] is True
    assert res["result"]["status"] == "READY"
    assert res["result"]["total_estimated_series"] == 20


def test_audit_signal_coverage_scores() -> None:
    res = handle_tool("audit_signal_coverage", {
        "services": [{"name": "checkout", "signals": ["rate", "errors", "duration"]}],
        "resources": [{"name": "db-pool", "signals": ["utilization", "saturation"]}],
        "log_fields": ["timestamp", "level", "service", "trace_id", "span_id", "message"],
        "log_format": "json",
    })
    assert res["ok"] is True
    data = res["result"]
    assert data["red_coverage_pct"] == 100.0
    assert data["use_coverage_pct"] == 66.7
    assert data["log_compliance_pct"] == 100.0
    assert data["status"] == "CONDITIONAL"


def test_evaluate_trace_sampling_tail_vs_head() -> None:
    tail_res = handle_tool("evaluate_trace_sampling", {
        "daily_spans": 10_000_000,
        "head_sample_rate": 0.05,
        "error_ratio": 0.01,
        "slow_ratio": 0.02,
        "tail_sampling": True,
        "capture_errors": True,
        "slow_trace_ms": 1500,
        "span_budget": 2_000_000,
    })
    assert tail_res["ok"] is True
    assert tail_res["result"]["verdict"] == "READY"
    assert tail_res["result"]["error_capture_pct"] == 100.0

    head_res = handle_tool("evaluate_trace_sampling", {
        "daily_spans": 10_000_000,
        "head_sample_rate": 0.05,
        "tail_sampling": False,
        "span_budget": 2_000_000,
    })
    assert head_res["ok"] is True
    assert head_res["result"]["verdict"] == "CONDITIONAL"
    assert head_res["result"]["error_capture_pct"] == 5.0


def test_audit_alert_routing_rules() -> None:
    res = handle_tool("audit_alert_routing", {
        "alerts": [
            {
                "name": "HighErrorRate",
                "severity": "critical",
                "owner": "platform-sre",
                "channel": "pager-core",
                "runbook_url": "https://example.com/runbooks/high-error",
                "dedup_minutes": 15,
                "for_window": "5m",
            },
            {
                "name": "HighLatency",
                "severity": "page",
                "owner": "",
                "channel": "pager-core",
                "runbook_url": "not-a-url",
                "dedup_minutes": 0,
            },
        ]
    })
    assert res["ok"] is True
    data = res["result"]
    assert data["status"] == "BLOCKED"
    assert data["page_alerts"] == 2
    assert data["blocker_count"] >= 2


def test_render_report_and_error_handling() -> None:
    rep = handle_tool("render_observability_report", {
        "service_name": "billing-api",
        "metrics": [{"name": "billing_calls_total", "type": "counter", "labels": [{"name": "code", "distinct_values": 6}]}],
        "services": [{"name": "billing-api", "signals": ["rate", "errors", "duration"]}],
        "log_fields": ["timestamp", "level", "service", "trace_id", "span_id", "message"],
        "sampling": {"daily_spans": 1000000, "head_sample_rate": 0.1, "tail_sampling": True, "span_budget": 500000},
        "alerts": [{"name": "BillingDown", "severity": "critical", "owner": "billing", "channel": "pager", "runbook_url": "https://example.com/rb/down", "dedup_minutes": 10, "for_window": "2m"}],
    })
    assert rep["ok"] is True
    assert rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]
    assert handle_tool("nope_tool", {})["ok"] is False
    assert handle_tool("evaluate_trace_sampling", {"daily_spans": -1})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_metric_cardinality", "--args", json.dumps({"metrics": [{"name": "up", "type": "gauge", "labels": []}]})]) == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["ok"] is True and out2["result"]["status"] == "READY"
    assert main(["--tool", "up", "--args", "{bad"]) == 2
