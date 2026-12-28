"""Tests for superai-mcp-quota-planner."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-mcp-quota-planner"
    assert manifest["slug"] == "mcp-quota-planner"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/mcp-quota-planner"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_simulate_token_bucket_throttling_and_refill() -> None:
    res = handle_tool(
        "simulate_token_bucket",
        {
            "capacity": 3,
            "refill_per_sec": 1,
            "events": [
                {"time_s": 0.0, "tool": "search", "cost": 2},
                {"time_s": 0.0, "tool": "search", "cost": 2},
                {"time_s": 1.0, "tool": "search", "cost": 2},
            ],
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["allowed_count"] == 2
    assert body["throttled_count"] == 1
    assert body["trace"][1]["retry_after_s"] == 1.0


def test_plan_tenant_quotas_weights_and_budget() -> None:
    res = handle_tool(
        "plan_tenant_quotas",
        {
            "total_rps": 100,
            "total_concurrency": 20,
            "reserve_pct": 20,
            "cost_per_call_usd": 0.01,
            "monthly_budget_usd": 100,
            "tenants": [
                {"id": "alpha", "weight": 3, "monthly_calls": 6000},
                {"id": "beta", "weight": 1, "monthly_calls": 2000},
            ],
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["usable_rps"] == 80.0
    assert body["usable_concurrency"] == 16
    assert body["allocations"][0]["rps_limit"] == 60.0
    assert body["within_monthly_budget"] is True


def test_detect_noisy_neighbors() -> None:
    res = handle_tool(
        "detect_noisy_neighbors",
        {
            "usage": [
                {"tenant_id": "hog", "calls": 700, "error_rate": 0.08, "peak_to_avg_ratio": 5.0},
                {"tenant_id": "calm1", "calls": 150, "error_rate": 0.01, "peak_to_avg_ratio": 1.2},
                {"tenant_id": "calm2", "calls": 150, "error_rate": 0.0, "peak_to_avg_ratio": 1.1},
            ]
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["noisy_count"] == 1
    assert body["noisy_neighbors"][0]["tenant_id"] == "hog"
    assert body["noisy_neighbors"][0]["recommended_action"] == "isolate_dedicated_pool"
    assert body["healthy_tenants"] == ["calm1", "calm2"]


def test_check_sla_headroom_healthy_and_risk() -> None:
    healthy = handle_tool("check_sla_headroom", {"arrival_rps": 10, "avg_latency_ms": 200, "max_concurrency": 10})
    assert healthy["ok"] is True
    assert healthy["result"]["status"] == "healthy"
    assert healthy["result"]["steady_concurrency_needed"] == 2.0

    risky = handle_tool("check_sla_headroom", {"arrival_rps": 40, "avg_latency_ms": 250, "max_concurrency": 8, "burst_factor": 1.5})
    assert risky["ok"] is True
    assert risky["result"]["status"] == "at_risk"
    assert risky["result"]["scale_up_delta"] > 0


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("simulate_token_bucket", {"capacity": 0, "refill_per_sec": 1, "events": [{}]})["ok"] is False
    assert handle_tool("plan_tenant_quotas", {"total_rps": 10, "total_concurrency": 2, "tenants": []})["ok"] is False
    assert handle_tool("check_sla_headroom", {"arrival_rps": 10, "avg_latency_ms": 0, "max_concurrency": 5})["ok"] is False


def test_zero_rps_headroom_edge_case() -> None:
    res = handle_tool("check_sla_headroom", {"arrival_rps": 0, "avg_latency_ms": 100, "max_concurrency": 4})
    assert res["ok"] is True
    assert res["result"]["status"] == "healthy"
    assert res["result"]["headroom_pct"] == 100.0


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(
        [
            "--tool", "check_sla_headroom",
            "--args", json.dumps({"arrival_rps": 20, "avg_latency_ms": 100, "max_concurrency": 10}),
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["utilization"] == 0.2
    assert main(["--tool", "check_sla_headroom", "--args", "{bad"]) == 1
