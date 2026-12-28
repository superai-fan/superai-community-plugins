"""Tests for llm-router-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import llm_router_sim as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

_MODELS = [
    {"id": "mini", "input_cost_per_1m": 0.3, "output_cost_per_1m": 1.0, "latency_ms": 350, "quality": 76, "availability": 0.99},
    {"id": "flag", "input_cost_per_1m": 3.0, "output_cost_per_1m": 12.0, "latency_ms": 950, "quality": 94, "availability": 0.995},
]
_REQUESTS = [
    {"id": f"r{i}", "task_type": "simple" if i % 2 == 0 else "complex", "input_tokens": 1000, "output_tokens": 300, "max_latency_ms": 1200, "min_quality": 75 if i % 2 == 0 else 90}
    for i in range(10)
]
_ROUTES = [
    {"match": "simple", "chain": ["mini", "flag"]},
    {"match": "complex", "chain": ["flag", "mini"]},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-llm-router-sim"
    assert manifest["slug"] == "llm-router-sim"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/llm-router-sim"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_replay_policy_deterministic_and_sla() -> None:
    r1 = mod.replay_policy(_MODELS, _REQUESTS, _ROUTES, seed=7)
    r2 = mod.replay_policy(_MODELS, _REQUESTS, _ROUTES, seed=7)
    assert r1 == r2
    assert r1["availability_pct"] == 100.0
    assert r1["sla_pass_pct"] == 100.0
    assert r1["quality_floor_pass_pct"] == 100.0
    assert r1["blended_cost_per_1m_tokens"] > 0


def test_summarize_outage_impact_triggers_fallback() -> None:
    res = mod.summarize_outage_impact(_MODELS, _REQUESTS, _ROUTES, outage_model_id="mini", seed=1)
    assert res["outage"]["fallback_rate_pct"] > 0
    assert res["deltas"]["total_cost_usd"] > 0


def test_compare_policies_ranks_best() -> None:
    policies = [
        {"name": "cheap_only", "routes": [{"match": "default", "chain": ["mini"]}]},
        {"name": "tiered", "routes": _ROUTES},
    ]
    comp = mod.compare_policies(_MODELS, _REQUESTS, policies, seed=42)
    assert comp["recommended"] == "tiered"


def test_audit_route_coverage() -> None:
    ok = mod.audit_route_coverage(_MODELS, _REQUESTS, _ROUTES)
    assert ok["fully_covered"] is True

    bad = mod.audit_route_coverage(_MODELS, _REQUESTS, [{"match": "simple", "chain": ["ghost"]}])
    assert bad["fully_covered"] is False
    assert bad["unknown_models"] == ["ghost"]
    assert bad["unmatched_requests"] == 5


def test_replay_policy_dropped_when_all_down() -> None:
    res = mod.replay_policy(_MODELS, _REQUESTS, _ROUTES, forced_down_models=["mini", "flag"])
    assert res["served_count"] == 0
    assert res["dropped_count"] == 10


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("audit_route_coverage", {"models": _MODELS, "requests": _REQUESTS, "routes": _ROUTES})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("replay_policy", {"models": [], "requests": _REQUESTS, "routes": _ROUTES})["ok"] is False
    assert mod.handle_tool("replay_policy", {"models": _MODELS, "requests": [], "routes": _ROUTES})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"models": _MODELS, "requests": _REQUESTS[:2], "routes": _ROUTES})
    assert mod.main(["--tool", "replay_policy", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["served_count"] == 2
