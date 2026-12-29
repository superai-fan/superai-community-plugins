"""Tests for tool-chain-budget plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tool_chain_budget as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tool-chain-budget"
    assert manifest["slug"] == "tool-chain-budget"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/tool-chain-budget"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_forecast_chain_compounding_and_caching() -> None:
    uncached = mod.forecast_chain(steps=6, system_tokens=1500, tool_tokens_per_step=600, cache_read_multiplier=1.0)
    cached = mod.forecast_chain(steps=6, system_tokens=1500, tool_tokens_per_step=600, cache_read_multiplier=0.1)
    assert cached["total_cost_usd"] < uncached["total_cost_usd"]
    assert uncached["peak_context_tokens"] > 4000
    assert len(uncached["per_step"]) == 6


def test_forecast_chain_detects_ceiling_breaches() -> None:
    res = mod.forecast_chain(steps=10, tool_tokens_per_step=1000, max_cost_usd=0.05, max_latency_ms=5000, max_context_tokens=5000)
    assert res["within_ceilings"] is False
    assert len(res["breaches"]) == 3


def test_compute_max_steps() -> None:
    out = mod.compute_max_steps(system_tokens=1000, tool_tokens_per_step=500, max_cost_usd=0.10, max_latency_ms=10000, max_context_tokens=8000)
    assert out["max_safe_steps"] >= 1
    assert out["binding_constraint"] in {"cost", "latency", "peak_context", "hard_cap_steps"}


def test_audit_step_plan_identifies_hotspots() -> None:
    plan = [
        {"name": "search", "tool_tokens": 200, "output_tokens": 100, "latency_ms": 300},
        {"name": "heavy_read", "tool_tokens": 5000, "output_tokens": 800, "latency_ms": 2000, "retry_rate": 0.5},
    ]
    res = mod.audit_step_plan(plan, system_tokens=500)
    assert res["cost_hotspot"] == "heavy_read"
    assert res["latency_hotspot"] == "heavy_read"
    assert res["step_count"] == 2


def test_compare_scenarios_recommends_cheapest_passing() -> None:
    res = mod.compare_scenarios([
        {"name": "raw", "steps": 6, "cache_read_multiplier": 1.0, "tool_tokens_per_step": 1000},
        {"name": "cached_trimmed", "steps": 6, "cache_read_multiplier": 0.1, "tool_tokens_per_step": 300},
    ], max_cost_usd=0.5)
    assert res["recommended"] == "cached_trimmed"


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("forecast_chain", {"steps": 3})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("forecast_chain", {"steps": 0})["ok"] is False
    assert mod.handle_tool("audit_step_plan", {"plan": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"steps": 4})
    assert mod.main(["--tool", "forecast_chain", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["steps"] == 4
