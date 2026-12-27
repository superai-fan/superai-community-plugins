"""Unit tests for cost-spike-rca."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    aggregate_variance_by_dimension,
    decompose_spend_variance,
    handle_tool_call,
    rank_root_cause_drivers,
    render_waterfall_svg,
)
from src.cost_spike_rca import main

BASELINE = [
    {"tenant": "acme", "model": "std", "region": "us-east", "units": 100, "unit_price": 2.0},
    {"tenant": "beta", "model": "flash", "region": "eu-west", "units": 200, "unit_price": 0.5},
    {"tenant": "churned", "model": "std", "region": "us-east", "units": 50, "unit_price": 2.0},
]

CURRENT = [
    {"tenant": "acme", "model": "std", "region": "us-east", "units": 150, "unit_price": 2.5},
    {"tenant": "acme", "model": "flagship", "region": "us-east", "units": 20, "unit_price": 8.0},
    {"tenant": "beta", "model": "flash", "region": "eu-west", "units": 200, "unit_price": 0.5},
    {"tenant": "newco", "model": "std", "region": "ap-east", "units": 80, "unit_price": 2.0},
]


def test_decompose_spend_variance_reconciles_exactly() -> None:
    res = decompose_spend_variance(BASELINE, CURRENT)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["baseline_total_usd"] == pytest.approx(400.0)
    assert res["current_total_usd"] == pytest.approx(795.0)
    assert res["total_delta_usd"] == pytest.approx(395.0)
    assert res["effects"]["new_tenants_usd"] == pytest.approx(160.0)
    assert res["effects"]["churned_tenants_usd"] == pytest.approx(-100.0)
    assert res["reconciliation_gap_usd"] == pytest.approx(0.0, abs=1e-6)
    assert len(res["bridge"]) == 7


def test_decompose_pure_volume_and_price() -> None:
    res = decompose_spend_variance(
        [{"tenant": "t1", "model": "m1", "units": 100, "unit_price": 1.0}],
        [{"tenant": "t1", "model": "m1", "units": 150, "unit_price": 1.2}],
    )
    assert res["effects"]["volume_effect_usd"] == pytest.approx(50.0)
    assert res["effects"]["price_effect_usd"] == pytest.approx(30.0)
    assert res["effects"]["mix_effect_usd"] == pytest.approx(0.0)


def test_rank_root_cause_drivers_orders_by_abs_delta() -> None:
    res = rank_root_cause_drivers(BASELINE, CURRENT, top_n=3)
    assert res["driver_count"] == 5
    assert len(res["drivers"]) == 3
    assert abs(res["drivers"][0]["delta_usd"]) >= abs(res["drivers"][1]["delta_usd"])
    assert res["drivers"][0]["tenant"] == "acme"


def test_render_waterfall_svg_is_standalone() -> None:
    res = render_waterfall_svg(BASELINE, CURRENT, title="Q4 Bridge <Test>")
    svg = res["svg"]
    assert svg.startswith("<svg ")
    assert svg.endswith("</svg>")
    assert "Q4 Bridge &lt;Test&gt;" in svg
    assert 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "href=" not in svg
    assert "src=" not in svg
    assert "https://" not in svg


def test_aggregate_variance_by_dimension() -> None:
    res = aggregate_variance_by_dimension(BASELINE, CURRENT, dimension="model")
    assert res["dimension"] == "model"
    assert res["group_count"] == 3
    assert res["groups"][0]["key"] == "std"
    assert res["groups"][0]["delta_usd"] == pytest.approx(235.0)


def test_empty_current_handles_full_churn() -> None:
    res = decompose_spend_variance(BASELINE, [])
    assert res["current_total_usd"] == 0.0
    assert res["effects"]["churned_tenants_usd"] == pytest.approx(-400.0)
    assert res["reconciliation_gap_usd"] == pytest.approx(0.0, abs=1e-6)


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="At least one"):
        decompose_spend_variance([], [])
    with pytest.raises(ValueError, match="dimension"):
        aggregate_variance_by_dimension(BASELINE, CURRENT, dimension="invalid")
    with pytest.raises(ValueError, match="top_n"):
        rank_root_cause_drivers(BASELINE, CURRENT, top_n=0)
    with pytest.raises(ValueError, match="width"):
        render_waterfall_svg(BASELINE, CURRENT, width=100)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("decompose_spend_variance", {"baseline": BASELINE, "current": CURRENT})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
