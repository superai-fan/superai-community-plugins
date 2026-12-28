"""Tests for plugin-bench-suite plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_bench_suite as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-bench-suite"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_validate_tool_spec_valid_and_defective() -> None:
    ok = mod.validate_tool_spec(mod.TOOL_SPEC)
    assert ok["valid"] is True
    assert ok["score"] == 100
    assert ok["tool_count"] == 5

    bad = mod.validate_tool_spec([
        {"name": "dup", "description": "short", "inputSchema": {"type": "object", "properties": {}, "required": ["x"]}},
        {"name": "dup", "description": "Valid duplicate tool entry.", "inputSchema": {"type": "object", "properties": {"a": {"type": "bogus", "enum": []}}}},
    ])
    assert bad["valid"] is False
    assert bad["error_count"] >= 4
    assert bad["score"] < 70


def test_generate_edge_cases_coverage() -> None:
    schema = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "minLength": 2},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            "mode": {"type": "string", "enum": ["fast", "deep"]},
        },
        "required": ["query"],
    }
    res = mod.generate_edge_cases(schema, tool_name="search")
    assert res["positive_cases"] >= 2
    assert res["negative_cases"] >= 5
    names = {c["name"] for c in res["cases"]}
    assert "minimal_valid" in names
    assert "missing_required_query" in names
    assert "below_min_limit" in names
    assert "above_max_limit" in names
    assert "invalid_enum_mode" in names


def test_compute_latency_stats_percentiles_and_sla() -> None:
    samples = [float(i) for i in range(1, 101)]
    ok = mod.compute_latency_stats(samples, sla_p95_ms=100.0, sla_p99_ms=100.0)
    assert ok["count"] == 100
    assert ok["min_ms"] == 1.0
    assert ok["max_ms"] == 100.0
    assert 49.0 <= ok["p50_ms"] <= 51.0
    assert 94.0 <= ok["p95_ms"] <= 96.0
    assert ok["sla_passed"] is True

    fail = mod.compute_latency_stats(samples, sla_p95_ms=50.0)
    assert fail["sla_passed"] is False
    assert len(fail["sla_failures"]) == 1


def test_benchmark_handler_and_self_benchmark() -> None:
    res = mod.run_self_benchmark(iterations=5, sla_p95_ms=50.0)
    assert res["total_calls"] == 15
    assert res["errors"] == 0
    assert res["error_rate"] == 0.0
    assert res["stats"]["sla_passed"] is True


def test_render_scorecard_grade_and_markdown() -> None:
    card = mod.render_scorecard("superai-demo", mod.TOOL_SPEC, samples_ms=[0.3, 0.5, 0.7], error_rate=0.0, sla_p95_ms=5.0)
    assert card["grade"] == "A"
    assert card["score"] == 100.0
    assert "## Plugin Scorecard: superai-demo" in card["markdown"]
    assert "SLA: PASS" in card["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("validate_tool_spec", {"tool_spec": mod.TOOL_SPEC})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "validate_tool_spec"

    assert mod.handle_tool("compute_latency_stats", {"samples_ms": []})["ok"] is False
    assert mod.handle_tool("compute_latency_stats", {"samples_ms": [-1.0]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_latency_stats", "--args", json.dumps({"samples_ms": [1.0, 2.0, 3.0], "sla_p95_ms": 5.0})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["sla_passed"] is True

    assert mod.main(["--tool", "compute_latency_stats", "--args", "{bad"]) == 2
