"""Unit tests for gpu-batch-econ."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_selfhost_vs_api,
    handle_tool_call,
    size_gpu_fleet,
    sweep_batch_economics,
    utilization_cost_curve,
)
from src.gpu_batch_econ import main


def test_sweep_batch_economics_finds_sla_optimum() -> None:
    res = sweep_batch_economics(gpu_hourly_usd=2.5, gpu_count=1, base_tps_batch1=50.0, vram_gb=80.0, model_vram_gb=18.0)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["recommended"] is not None
    assert res["recommended"]["meets_sla"] is True
    assert res["points"][-1]["fits_vram"] is False
    assert res["points"][0]["cost_per_1m_tokens_usd"] > res["recommended"]["cost_per_1m_tokens_usd"]


def test_utilization_cost_curve_monotonic() -> None:
    res = utilization_cost_curve(gpu_hourly_usd=3.0, peak_tps=1000.0, utilizations_pct=[20.0, 50.0, 80.0])
    costs = [r["cost_per_1m_tokens_usd"] for r in res["curve"]]
    assert costs[0] > costs[1] > costs[2]


def test_compare_selfhost_vs_api_breakeven() -> None:
    low = compare_selfhost_vs_api(monthly_tokens_millions=50.0, selfhost_cost_per_1m_usd=0.8, api_cost_per_1m_usd=3.0, monthly_ops_overhead_usd=500.0)
    high = compare_selfhost_vs_api(monthly_tokens_millions=500.0, selfhost_cost_per_1m_usd=0.8, api_cost_per_1m_usd=3.0, monthly_ops_overhead_usd=500.0)
    assert low["recommended"] == "api"
    assert high["recommended"] == "selfhost"
    assert high["breakeven_tokens_millions"] == pytest.approx(500.0 / 2.2, abs=0.05)


def test_compare_selfhost_unreachable_when_api_cheaper() -> None:
    res = compare_selfhost_vs_api(monthly_tokens_millions=100.0, selfhost_cost_per_1m_usd=2.0, api_cost_per_1m_usd=1.0)
    assert res["breakeven_tokens_millions"] is None
    assert res["recommended"] == "api"


def test_size_gpu_fleet_n_plus_1() -> None:
    res = size_gpu_fleet(target_peak_tps=2000.0, single_replica_tps=800.0, gpu_hourly_usd=2.0, gpus_per_replica=2, headroom_pct=20.0, include_n_plus_1=True)
    # 2000 * 1.2 = 2400 -> 3 base + 1 = 4 replicas * 2 GPUs = 8 GPUs
    assert res["base_replicas"] == 3
    assert res["total_replicas"] == 4
    assert res["total_gpus"] == 8


def test_batch_size_one_single_point() -> None:
    res = sweep_batch_economics(gpu_hourly_usd=2.0, batch_sizes=[1])
    assert len(res["points"]) == 1
    assert res["points"][0]["batch_size"] == 1


def test_validation_errors_including_empty_lists() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        sweep_batch_economics(gpu_hourly_usd=2.0, batch_sizes=[])
    with pytest.raises(ValueError, match="non-empty"):
        utilization_cost_curve(gpu_hourly_usd=2.0, peak_tps=500.0, utilizations_pct=[])
    with pytest.raises(ValueError, match="<= 100"):
        sweep_batch_economics(gpu_hourly_usd=2.0, utilization_pct=120.0)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("size_gpu_fleet", {"target_peak_tps": 1000.0, "single_replica_tps": 500.0, "gpu_hourly_usd": 2.0})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
