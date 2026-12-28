"""Unit tests for finops-unit-kpi."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_cost_elasticity,
    compute_unit_cost_series,
    detect_unit_cost_anomalies,
    generate_unit_kpi_brief,
    handle_tool_call,
)
from src.finops_unit_kpi import main


def _improving_periods() -> list[dict]:
    return [
        {"period": "M1", "spend_usd": 1000, "driver_count": 1000},
        {"period": "M2", "spend_usd": 1500, "driver_count": 2000},
        {"period": "M3", "spend_usd": 2000, "driver_count": 3200},
        {"period": "M4", "spend_usd": 2400, "driver_count": 4500},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-finops-unit-kpi"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_unit_cost_series",
        "calculate_cost_elasticity",
        "detect_unit_cost_anomalies",
        "generate_unit_kpi_brief",
    }


def test_compute_unit_cost_improving():
    res = compute_unit_cost_series(_improving_periods(), driver_name="order")
    assert res["efficiency_trend"] == "improving"
    assert res["overall_change_pct"] < -30.0


def test_calculate_cost_elasticity_sublinear_and_superlinear():
    sub = calculate_cost_elasticity(_improving_periods())
    assert sub["scaling_profile"] == "sublinear_economies_of_scale"
    assert sub["cost_elasticity"] < 0.85

    sup = calculate_cost_elasticity([
        {"spend_usd": 100, "driver_count": 100},
        {"spend_usd": 300, "driver_count": 200},
        {"spend_usd": 800, "driver_count": 350},
    ])
    assert sup["scaling_profile"] == "superlinear_cost_risk"


def test_detect_unit_cost_anomalies():
    periods = [
        {"period": "W1", "spend_usd": 100, "driver_count": 100},
        {"period": "W2", "spend_usd": 105, "driver_count": 105},
        {"period": "W3", "spend_usd": 98, "driver_count": 98},
        {"period": "W4", "spend_usd": 200, "driver_count": 100},
    ]
    res = detect_unit_cost_anomalies(periods, jump_threshold_pct=25.0, window_size=3)
    assert res["anomaly_count"] == 1
    assert res["anomalies"][0]["period"] == "W4"


def test_generate_unit_kpi_brief_and_dispatch():
    brief = handle_tool_call("generate_unit_kpi_brief", {"periods": _improving_periods(), "driver_name": "dau"})
    assert brief["unit_cost"]["driver_name"] == "dau"
    assert brief["elasticity"] is not None
    assert len(brief["highlights"]) >= 2


def test_zero_driver_period_safe():
    res = compute_unit_cost_series([{"period": "P1", "spend_usd": 10, "driver_count": 0}])
    assert res["series"][0]["unit_cost_usd"] == 0.0


def test_degrading_trend_flag():
    res = compute_unit_cost_series([
        {"period": "P1", "spend_usd": 100, "driver_count": 100},
        {"period": "P2", "spend_usd": 200, "driver_count": 100},
    ])
    assert res["efficiency_trend"] == "degrading"


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        compute_unit_cost_series([])
    with pytest.raises(ValueError):
        calculate_cost_elasticity([{"spend_usd": 10, "driver_count": 10}])
    with pytest.raises(ValueError):
        detect_unit_cost_anomalies([{"spend_usd": 1, "driver_count": 1}])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
