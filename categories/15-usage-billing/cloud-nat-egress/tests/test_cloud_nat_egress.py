"""Unit tests for cloud-nat-egress."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_service_endpoints,
    calculate_nat_fleet_bill,
    compare_nat_vs_endpoint,
    find_interface_breakeven,
    handle_tool_call,
)
from src.cloud_nat_egress import main


def test_compare_gateway_endpoint_always_wins() -> None:
    res = compare_nat_vs_endpoint(monthly_gb=1000.0, endpoint_type="gateway")
    assert res["plugin_id"] == PLUGIN_ID
    assert res["endpoint_total_cost_usd"] == 0.0
    assert res["monthly_savings_usd"] == pytest.approx(45.0)
    assert res["recommendation"] == "switch_to_endpoint"


def test_compare_interface_high_vs_low_volume() -> None:
    low = compare_nat_vs_endpoint(monthly_gb=100.0, endpoint_type="interface", az_count=2)
    high = compare_nat_vs_endpoint(monthly_gb=5000.0, endpoint_type="interface", az_count=2)
    assert low["recommendation"] == "keep_on_nat"
    assert high["recommendation"] == "switch_to_endpoint"
    assert high["monthly_savings_usd"] > 100.0


def test_audit_service_endpoints_ranks_savings() -> None:
    res = audit_service_endpoints(
        [
            {"service": "object-store", "endpoint_type": "gateway", "monthly_gb": 10000.0},
            {"service": "registry", "endpoint_type": "interface", "monthly_gb": 4000.0},
            {"service": "tiny-api", "endpoint_type": "interface", "monthly_gb": 50.0},
        ]
    )
    assert res["switch_recommended_count"] == 2
    assert res["services"][0]["service"] == "object-store"


def test_calculate_nat_fleet_bill() -> None:
    res = calculate_nat_fleet_bill(nat_gateways=3, total_monthly_gb=10000.0)
    assert res["fixed_monthly_usd"] == pytest.approx(3 * 730.0 * 0.045, abs=0.05)
    assert res["processing_monthly_usd"] == pytest.approx(450.0)
    assert res["total_annual_usd"] == pytest.approx(res["total_monthly_usd"] * 12.0, abs=0.2)


def test_find_interface_breakeven_scales_with_az() -> None:
    res = find_interface_breakeven(az_counts=[1, 2, 3])
    assert len(res["thresholds"]) == 3
    assert res["thresholds"][2]["breakeven_monthly_gb"] > res["thresholds"][0]["breakeven_monthly_gb"]


def test_interface_unreachable_when_ep_rate_higher() -> None:
    res = compare_nat_vs_endpoint(monthly_gb=500.0, endpoint_type="interface", nat_per_gb_usd=0.01, endpoint_per_gb_usd=0.02)
    assert res["breakeven_monthly_gb"] is None
    assert res["recommendation"] == "keep_on_nat"


def test_validation_errors_including_empty_lists() -> None:
    with pytest.raises(ValueError, match="endpoint_type"):
        compare_nat_vs_endpoint(100.0, endpoint_type="mesh")
    with pytest.raises(ValueError, match="non-empty"):
        audit_service_endpoints([])
    with pytest.raises(ValueError, match="Duplicate"):
        audit_service_endpoints([{"service": "s1", "monthly_gb": 10}, {"service": "s1", "monthly_gb": 20}])
    with pytest.raises(ValueError, match="non-empty"):
        find_interface_breakeven(az_counts=[])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("calculate_nat_fleet_bill", {"nat_gateways": 2, "total_monthly_gb": 1000.0})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
