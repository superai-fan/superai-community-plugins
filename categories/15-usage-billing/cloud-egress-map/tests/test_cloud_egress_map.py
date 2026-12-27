"""Unit tests for cloud-egress-map."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    aggregate_by_service_pair,
    analyze_traffic_matrix,
    handle_tool_call,
    recommend_colocation_moves,
    simulate_compression_savings,
)
from src.cloud_egress_map import main

SAMPLE_FLOWS = [
    {"src_service": "api", "dst_service": "db", "src_region": "us-east", "src_az": "a", "dst_region": "us-east", "dst_az": "b", "monthly_gb": 10000},
    {"src_service": "db", "dst_service": "api", "src_region": "us-east", "src_az": "b", "dst_region": "us-east", "dst_az": "a", "monthly_gb": 2000},
    {"src_service": "api", "dst_service": "ml", "src_region": "us-east", "src_az": "a", "dst_region": "eu-west", "dst_az": "a", "monthly_gb": 3000},
    {"src_service": "cdn", "dst_service": "users", "src_region": "us-east", "src_az": "a", "dst_region": "internet", "monthly_gb": 500, "is_internet": True},
    {"src_service": "worker", "dst_service": "db", "src_region": "us-east", "src_az": "b", "dst_region": "us-east", "dst_az": "b", "monthly_gb": 4000},
]


def test_analyze_traffic_matrix_scopes() -> None:
    res = analyze_traffic_matrix(SAMPLE_FLOWS)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["flow_count"] == 5
    scopes = res["breakdown_by_scope"]
    assert scopes["same_az"]["monthly_cost_usd"] == 0.0
    assert scopes["cross_az"]["monthly_cost_usd"] == pytest.approx(120.0)
    assert scopes["cross_region"]["monthly_cost_usd"] == pytest.approx(60.0)
    assert scopes["internet_egress"]["monthly_cost_usd"] == pytest.approx(45.0)
    assert res["total_monthly_cost_usd"] == pytest.approx(225.0)


def test_recommend_colocation_moves_finds_savings() -> None:
    res = recommend_colocation_moves(SAMPLE_FLOWS, pinned_services=["db", "users"])
    assert res["recommendation_count"] >= 1
    top = res["recommendations"][0]
    assert top["service"] in {"api", "ml"}
    assert top["monthly_savings_usd"] > 0.0
    assert all(r["service"] != "db" for r in res["recommendations"])


def test_simulate_compression_savings() -> None:
    res = simulate_compression_savings(SAMPLE_FLOWS, compression_ratio_pct=50.0, local_cache_hit_pct=20.0)
    assert res["effective_reduction_pct"] == pytest.approx(60.0)
    assert res["projected_monthly_cost_usd"] == pytest.approx(225.0 * 0.4, abs=0.05)


def test_aggregate_by_service_pair_merges_directions() -> None:
    res = aggregate_by_service_pair(SAMPLE_FLOWS)
    assert res["pair_count"] == 4
    top = res["pairs"][0]
    assert {top["service_a"], top["service_b"]} == {"api", "db"}
    assert top["edge_count"] == 2
    assert top["monthly_gb"] == pytest.approx(12000.0)


def test_all_same_az_is_free() -> None:
    res = analyze_traffic_matrix([SAMPLE_FLOWS[4]])
    assert res["total_monthly_cost_usd"] == 0.0


def test_custom_rates_override() -> None:
    res = analyze_traffic_matrix([SAMPLE_FLOWS[0]], rates_per_gb={"cross_az": 0.02})
    assert res["total_monthly_cost_usd"] == pytest.approx(200.0)


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        analyze_traffic_matrix([])
    with pytest.raises(ValueError, match="src_service"):
        analyze_traffic_matrix([{"src_service": "", "dst_service": "db", "monthly_gb": 10}])
    with pytest.raises(ValueError, match="compression_ratio_pct"):
        simulate_compression_savings(SAMPLE_FLOWS, compression_ratio_pct=99.0)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("aggregate_by_service_pair", {"flows": SAMPLE_FLOWS})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
