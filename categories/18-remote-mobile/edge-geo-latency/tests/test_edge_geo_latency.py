"""Unit tests for edge-geo-latency."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    estimate_pair_rtt,
    evaluate_pop_coverage,
    handle_tool_call,
    list_reference_pops,
    optimize_pop_placement,
)
from src.edge_geo_latency import main


def _sample_regions() -> list[dict]:
    return [
        {"name": "Tokyo-Users", "lat": 35.6762, "lon": 139.6503, "traffic_pct": 40},
        {"name": "Berlin-Users", "lat": 52.5200, "lon": 13.4050, "traffic_pct": 35},
        {"name": "NYC-Users", "lat": 40.7128, "lon": -74.0060, "traffic_pct": 25},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-edge-geo-latency"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "estimate_pair_rtt",
        "evaluate_pop_coverage",
        "optimize_pop_placement",
        "list_reference_pops",
    }


def test_estimate_pair_rtt_zero_and_cross_region() -> None:
    same = estimate_pair_rtt(35.6762, 139.6503, 35.6762, 139.6503, processing_ms=5.0)
    assert same["great_circle_km"] == 0.0
    assert same["estimated_rtt_ms"] == 5.0

    sg = estimate_pair_rtt(35.6762, 139.6503, 1.3521, 103.8198)
    assert 5000 < sg["great_circle_km"] < 5600
    assert 60 < sg["estimated_rtt_ms"] < 100


def test_estimate_pair_rtt_invalid_coords() -> None:
    with pytest.raises(ValueError, match="Latitude"):
        estimate_pair_rtt(95.0, 0.0, 0.0, 0.0)
    with pytest.raises(ValueError, match="Longitude"):
        estimate_pair_rtt(0.0, 200.0, 0.0, 0.0)


def test_evaluate_pop_coverage_and_failover() -> None:
    cov = evaluate_pop_coverage(_sample_regions(), sla_rtt_ms=50.0)
    assert cov["region_count"] == 3
    assert cov["sla_coverage_pct"] == 100.0
    tokyo = cov["assignments"][0]
    assert tokyo["primary_pop"] == "ap-east"
    assert tokyo["failover_penalty_ms"] > 0


def test_optimize_pop_placement_monotonic_improvement() -> None:
    opt = optimize_pop_placement(_sample_regions(), k=3, sla_rtt_ms=50.0)
    assert opt["k"] == 3
    rtts = [step["weighted_avg_rtt_ms"] for step in opt["progression"]]
    assert rtts[0] >= rtts[1] >= rtts[2]
    assert opt["final_sla_coverage_pct"] == 100.0


def test_list_reference_pops_filter() -> None:
    all_pops = list_reference_pops()
    assert all_pops["count"] == 8
    eu = list_reference_pops(region="EU")
    assert eu["count"] == 2
    assert all(p["region"] == "EU" for p in eu["pops"])


def test_single_pop_failover_equals_primary() -> None:
    one = evaluate_pop_coverage(_sample_regions()[:1], pops=[{"id": "only", "lat": 0.0, "lon": 0.0}])
    assert one["assignments"][0]["failover_penalty_ms"] == 0.0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("list_reference_pops", {"region": "APAC"})
    assert res["count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
