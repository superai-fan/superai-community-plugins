"""Tests for model-route-policy plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import model_route_policy as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-model-route-policy"
    assert manifest["slug"] == "model-route-policy"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/model-route-policy"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_score_models_filters_hard_constraints() -> None:
    res = mod.score_models(
        constraints={
            "requires_vision": True,
            "requires_tools": True,
            "min_context": 128000,
            "min_privacy_tier": "confidential",
            "allowed_regions": ["eu"],
        },
        weights={"quality": 0.2, "cost": 0.6, "speed": 0.2},
    )
    ids = [m["model_id"] for m in res["ranked"]]
    assert ids[0] == "alpha-mini"
    assert "gamma-lite" not in ids
    assert "local-compact" not in ids
    assert len(res["rejected"]) >= 4


def test_score_models_quality_weight_prefers_flagship() -> None:
    res = mod.score_models(
        weights={"quality": 1.0, "cost": 0.0, "speed": 0.0},
    )
    assert res["ranked"][0]["model_id"] == "alpha-flagship"
    assert res["weights"] == {"quality": 1.0, "cost": 0.0, "speed": 0.0}


def test_build_fallback_chain_diverse_providers() -> None:
    res = mod.build_fallback_chain(
        constraints={"requires_tools": True, "requires_json_mode": True},
        max_depth=3,
        prefer_diverse_providers=True,
    )
    assert res["chain_length"] == 3
    assert res["unique_providers"] == 3
    assert res["chain"][0]["role"] == "primary"
    assert res["chain"][1]["role"] == "fallback_1"
    assert res["chain"][2]["role"] == "fallback_2"
    assert res["chain"][2]["worst_case_cumulative_latency_ms"] >= res["chain"][1]["worst_case_cumulative_latency_ms"]


def test_simulate_workload_savings_and_unroutable() -> None:
    tasks = [
        {"id": "t1", "input_tokens": 1000, "output_tokens": 300, "requires_tools": True},
        {"id": "t2", "input_tokens": 5000, "output_tokens": 800, "requires_vision": True},
        {"id": "t3", "input_tokens": 1000, "output_tokens": 200, "min_context": 9000000},
    ]
    policy = {"weights": {"quality": 0.1, "cost": 0.7, "speed": 0.2}}
    res = mod.simulate_workload(tasks, policy=policy, baseline_model_id="alpha-flagship")
    assert res["total_tasks"] == 3
    assert res["routed_tasks"] == 2
    assert len(res["unroutable_tasks"]) == 1
    assert res["unroutable_tasks"][0]["task_id"] == "t3"
    assert res["estimated_savings_usd"] > 0
    assert res["estimated_savings_pct"] > 50.0


def test_validate_policy_valid_and_invalid() -> None:
    good = mod.validate_policy({"weights": {"quality": 2, "cost": 1, "speed": 1}, "max_depth": 2})
    assert good["valid"] is True
    assert good["warnings"]
    assert good["normalized_policy"]["weights"]["quality"] == 0.5

    bad = mod.validate_policy({
        "weights": {"quality": -1, "cost": 1, "speed": 0},
        "constraints": {"min_context": 0, "min_privacy_tier": "top-secret"},
        "max_depth": 0,
    })
    assert bad["valid"] is False
    assert len(bad["errors"]) == 4


def test_list_catalog_filtering() -> None:
    restricted = mod.list_catalog(min_privacy_tier="restricted")
    assert restricted["total"] == 1
    assert restricted["models"][0]["id"] == "local-compact"

    vision = mod.list_catalog(requires_vision=True, requires_tools=True)
    assert vision["total"] == 4


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("list_catalog", {})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "list_catalog"
    assert ok["result"]["total"] == 8

    assert mod.handle_tool("score_models", {"weights": {"quality": 0, "cost": 0, "speed": 0}})["ok"] is False
    assert mod.handle_tool("build_fallback_chain", {"max_depth": 0})["ok"] is False
    assert mod.handle_tool("simulate_workload", {"tasks": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main(["--tool", "score_models", "--args", json.dumps({"constraints": {"min_privacy_tier": "restricted"}})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["ranked"][0]["model_id"] == "local-compact"
