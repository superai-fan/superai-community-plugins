"""Unit tests for llm-latency-cost."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_e2e_latency,
    compute_pareto_models,
    handle_tool_call,
    recommend_under_constraints,
    render_pareto_svg,
)
from src.llm_latency_cost import main


def _models() -> list[dict]:
    return [
        {"name": "fast_mini", "input_per_1m": 0.2, "output_per_1m": 0.8, "ttft_ms": 150, "tps": 150, "quality": 0.80},
        {"name": "balanced", "input_per_1m": 1.2, "output_per_1m": 4.8, "ttft_ms": 350, "tps": 80, "quality": 0.90},
        {"name": "dominated", "input_per_1m": 4.0, "output_per_1m": 16.0, "ttft_ms": 900, "tps": 30, "quality": 0.85},
        {"name": "flagship", "input_per_1m": 5.0, "output_per_1m": 20.0, "ttft_ms": 700, "tps": 55, "quality": 0.96},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-llm-latency-cost"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_pareto_models",
        "recommend_under_constraints",
        "compare_e2e_latency",
        "render_pareto_svg",
    }


def test_compute_pareto_models_filters_dominated():
    res = compute_pareto_models(_models(), include_quality=True)
    assert "dominated" in res["dominated_models"]
    frontier_names = {m["name"] for m in res["pareto_frontier"]}
    assert {"fast_mini", "balanced", "flagship"} == frontier_names


def test_compute_pareto_cost_latency_only():
    res = compute_pareto_models(_models(), include_quality=False)
    assert res["pareto_frontier"][0]["name"] == "fast_mini"


def test_recommend_under_constraints():
    res = recommend_under_constraints(_models(), max_blended_cost_per_1m=3.0, min_quality=0.88)
    assert res["feasible"] is True
    assert res["recommended"]["name"] == "balanced"


def test_recommend_infeasible():
    res = recommend_under_constraints(_models(), max_blended_cost_per_1m=0.05, min_quality=0.99)
    assert res["feasible"] is False
    assert res["recommended"] is None


def test_compare_e2e_latency():
    res = compare_e2e_latency(_models()[:2], output_lengths=[100, 1000])
    assert res["matrix"][0]["e2e_ms_by_length"]["1000_tok"] > res["matrix"][0]["e2e_ms_by_length"]["100_tok"]


def test_render_pareto_svg_and_dispatch():
    res = handle_tool_call("render_pareto_svg", {"models": _models(), "title": "My Frontier"})
    assert "<svg" in res["svg"]
    assert "</svg>" in res["svg"]
    assert "My Frontier" in res["svg"]
    assert "fast_mini" in res["svg"]


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        compute_pareto_models([])
    with pytest.raises(ValueError):
        compute_pareto_models([{"name": "bad", "tps": 0}])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
