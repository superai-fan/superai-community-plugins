"""Tests for superai-prompt-chain-eval."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-prompt-chain-eval"
    assert manifest["slug"] == "prompt-chain-eval"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/prompt-chain-eval"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_validate_chain_contracts_happy_path() -> None:
    res = handle_tool(
        "validate_chain_contracts",
        {
            "initial_inputs": ["query"],
            "initial_types": {"query": "string"},
            "final_outputs": ["answer"],
            "steps": [
                {"id": "retrieve", "inputs": ["query"], "outputs": ["docs"], "input_types": {"query": "string"}, "output_types": {"docs": "array"}},
                {"id": "answer", "inputs": ["query", "docs"], "outputs": ["answer"], "input_types": {"docs": "array"}},
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["valid"] is True
    assert res["result"]["execution_order"] == ["retrieve", "answer"]
    assert res["result"]["warnings"] == []


def test_validate_chain_contracts_issues_and_cycles() -> None:
    res = handle_tool(
        "validate_chain_contracts",
        {
            "steps": [
                {"id": "a", "inputs": ["b_out", "ghost"], "outputs": ["a_out"], "output_types": {"a_out": "string"}},
                {"id": "b", "inputs": ["a_out"], "outputs": ["b_out"], "input_types": {"a_out": "number"}},
            ],
            "final_outputs": ["missing_final"],
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["valid"] is False
    codes = {i["code"] for i in body["issues"]}
    assert {"missing_binding", "cycle_detected", "type_mismatch", "missing_final_output"}.issubset(codes)


def test_simulate_chain_retries_and_fallback() -> None:
    res = handle_tool(
        "simulate_chain",
        {
            "initial_inputs": ["raw"],
            "runs": 1000,
            "steps": [
                {"id": "parse", "inputs": ["raw"], "outputs": ["obj"], "error_rate": 0.2, "retries": 1},
                {"id": "synth", "inputs": ["obj"], "outputs": ["out"], "error_rate": 0.1, "has_fallback": True, "fallback_success_rate": 0.9},
            ],
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert 0.94 < body["end_to_end_success_prob"] < 0.96
    assert body["weakest_step"] == "parse"
    assert body["fallback_coverage_ratio"] == 0.5


def test_analyze_truncation_loss() -> None:
    res = handle_tool(
        "analyze_truncation_loss",
        {
            "initial_tokens": 1000,
            "loss_warn_threshold": 0.15,
            "steps": [
                {"id": "s1", "inputs": ["x"], "outputs": ["y"], "prompt_overhead_tokens": 200, "max_input_tokens": 1000, "output_expansion_ratio": 0.5},
                {"id": "s2", "inputs": ["y"], "outputs": ["z"], "max_input_tokens": 500, "output_tokens": 200},
            ],
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["total_dropped_tokens"] == 200
    assert body["cumulative_loss_ratio"] == 0.2
    assert body["flagged_steps"] == ["s1"]


def test_compute_waterfall_parallel_critical_path() -> None:
    res = handle_tool(
        "compute_waterfall",
        {
            "initial_inputs": ["q"],
            "cost_budget_usd": 0.05,
            "latency_budget_ms": 600,
            "steps": [
                {"id": "fast", "inputs": ["q"], "outputs": ["f"], "latency_ms": 150, "input_tokens": 500, "output_tokens": 100, "input_cost_per_1k": 0.01, "output_cost_per_1k": 0.02},
                {"id": "slow", "inputs": ["q"], "outputs": ["s"], "latency_ms": 400, "cost_usd": 0.01},
                {"id": "merge", "inputs": ["f", "s"], "outputs": ["m"], "latency_ms": 100, "cost_usd": 0.005},
            ],
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["sequential_latency_ms"] == 650.0
    assert body["critical_path_latency_ms"] == 500.0
    assert body["parallel_savings_ms"] == 150.0
    assert body["critical_path"] == ["slow", "merge"]
    assert body["within_cost_budget"] is True
    assert body["within_latency_budget"] is True


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("validate_chain_contracts", {"steps": []})["ok"] is False
    assert handle_tool("simulate_chain", {"steps": [{"id": "s1", "error_rate": 1.5}]})["ok"] is False
    assert handle_tool("compute_waterfall", {"steps": [{"id": "a", "inputs": ["a"], "outputs": ["a"]}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(
        [
            "--tool", "analyze_truncation_loss",
            "--args", json.dumps({"initial_tokens": 500, "steps": [{"id": "s1", "max_input_tokens": 400}]}),
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_dropped_tokens"] == 100
    assert main(["--tool", "simulate_chain", "--args", "{bad"]) == 1
