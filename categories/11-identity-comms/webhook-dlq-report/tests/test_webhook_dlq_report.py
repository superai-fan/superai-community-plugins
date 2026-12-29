"""Tests for webhook-dlq-report plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_dlq_report as mod


def _sample_deliveries() -> list[dict]:
    rows = [{"endpoint": "ep-healthy", "status": 200, "latency_ms": 80 + i, "attempts": 1} for i in range(10)]
    rows.extend([
        {"endpoint": "ep-flaky", "status": 200, "latency_ms": 150, "attempts": 1},
        {"endpoint": "ep-flaky", "status": 503, "latency_ms": 2000, "attempts": 3},
        {"endpoint": "ep-flaky", "status": "timeout", "latency_ms": 5000, "attempts": 3},
        {"endpoint": "ep-flaky", "status": 429, "latency_ms": 120, "attempts": 2},
        {"endpoint": "ep-flaky", "status": "tls_error", "latency_ms": 300, "attempts": 1},
    ])
    return rows


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-webhook-dlq-report"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_aggregate_endpoint_outcomes() -> None:
    res = mod.aggregate_endpoint_outcomes(_sample_deliveries())
    assert res["endpoint_count"] == 2
    by_ep = {e["endpoint"]: e for e in res["endpoints"]}
    assert by_ep["ep-healthy"]["success_rate_pct"] == 100.0
    assert by_ep["ep-flaky"]["outcomes"]["timeout"] == 1
    assert by_ep["ep-flaky"]["outcomes"]["tls_error"] == 1


def test_rank_flaky_endpoints_flags_circuit() -> None:
    res = mod.rank_flaky_endpoints(_sample_deliveries(), min_attempts=5, slo_target_pct=99.0)
    assert res["ranked"][0]["endpoint"] == "ep-flaky"
    assert res["ranked"][0]["circuit_recommended"] is True
    assert res["ranked"][1]["slo_met"] is True


def test_recommend_retry_adjustments() -> None:
    res = mod.recommend_retry_adjustments([
        {"endpoint": "ep-x", "status": 410},
        {"endpoint": "ep-x", "status": 401},
        {"endpoint": "ep-x", "status": 429},
        {"endpoint": "ep-x", "status": "tls_error"},
    ])
    recs = " ".join(res["adjustments"][0]["recommendations"])
    assert "404/410" in recs
    assert "signing key" in recs
    assert "Retry-After" in recs
    assert "TLS" in recs


def test_compute_delivery_slo_report() -> None:
    res = mod.compute_delivery_slo_report(_sample_deliveries(), target_slo_pct=99.0)
    assert res["total_deliveries"] == 15
    assert res["failed"] == 4
    assert res["slo_met"] is False
    assert res["error_budget_consumed_pct"] > 100.0


def test_render_scorecard_markdown() -> None:
    md = mod.render_scorecard_markdown(_sample_deliveries(), title="Daily Scorecard")
    assert "# Daily Scorecard" in md["content"]
    assert "| ep-flaky |" in md["content"]


def test_empty_deliveries_handled() -> None:
    res = mod.compute_delivery_slo_report([], target_slo_pct=99.9)
    assert res["total_deliveries"] == 0
    assert res["slo_met"] is True


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("rank_flaky_endpoints", {"deliveries": [], "min_attempts": 0})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"deliveries": _sample_deliveries(), "target_slo_pct": 99.0})
    assert mod.main(["--tool", "compute_delivery_slo_report", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_deliveries"] == 15
