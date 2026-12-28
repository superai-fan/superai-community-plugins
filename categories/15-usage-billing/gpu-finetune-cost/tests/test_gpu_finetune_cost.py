"""Unit tests for gpu-finetune-cost."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_finetune_tco,
    estimate_training_run_cost,
    find_breakeven_volume,
    handle_tool_call,
    retrain_cadence_matrix,
)
from src.gpu_finetune_cost import main


def test_estimate_training_run_cost_lora_cheaper_than_full() -> None:
    lora = estimate_training_run_cost(model_params_billions=8.0, dataset_tokens_millions=10.0, method="lora")
    full = estimate_training_run_cost(model_params_billions=8.0, dataset_tokens_millions=10.0, method="full")
    assert lora["plugin_id"] == PLUGIN_ID
    assert full["gpu_count"] > lora["gpu_count"]
    assert lora["total_run_cost_usd"] < full["total_run_cost_usd"]


def test_compare_finetune_tco_low_vs_high_volume() -> None:
    low = compare_finetune_tco(monthly_requests=20_000)
    high = compare_finetune_tco(monthly_requests=2_000_000)
    assert low["recommended_strategy"] == "prompt_api"
    assert high["recommended_strategy"] == "lora_finetune"
    assert high["max_savings_usd"] > 0.0


def test_compare_finetune_tco_serverless_hosting_mode() -> None:
    res = compare_finetune_tco(monthly_requests=500_000, use_dedicated_hosting=False)
    by_s = {o["strategy"]: o for o in res["options"]}
    assert by_s["lora_finetune"]["monthly_inference_usd"] > 0.0
    assert by_s["lora_finetune"]["monthly_ops_and_hosting_usd"] == pytest.approx(250.0)


def test_find_breakeven_volume_reachable_and_consistent() -> None:
    be = find_breakeven_volume(method="lora")
    assert be["reachable"] is True
    assert be["breakeven_monthly_requests"] is not None
    reqs = be["breakeven_monthly_requests"]
    at_be = compare_finetune_tco(monthly_requests=reqs)
    by_s = {o["strategy"]: o for o in at_be["options"]}
    assert by_s["lora_finetune"]["horizon_tco_usd"] <= by_s["prompt_api"]["horizon_tco_usd"] + 5.0


def test_find_breakeven_volume_unreachable_when_ft_more_expensive() -> None:
    be = find_breakeven_volume(
        use_dedicated_hosting=False,
        prompt_api_input_per_1m=0.1,
        prompt_api_output_per_1m=0.2,
        finetune_input_per_1m=5.0,
        finetune_output_per_1m=10.0,
    )
    assert be["reachable"] is False
    assert be["breakeven_monthly_requests"] is None


def test_retrain_cadence_matrix_increases_tco() -> None:
    res = retrain_cadence_matrix(monthly_requests=500_000, cadences_per_year=[2, 12, 24])
    assert len(res["scenarios"]) == 3
    assert res["scenarios"][2]["lora_tco_usd"] > res["scenarios"][0]["lora_tco_usd"]
    assert res["scenarios"][0]["prompt_api_tco_usd"] == res["scenarios"][2]["prompt_api_tco_usd"]


def test_validation_errors_including_empty_cadences() -> None:
    with pytest.raises(ValueError, match="method"):
        estimate_training_run_cost(method="qlora_invalid")
    with pytest.raises(ValueError, match="gpu_profile"):
        estimate_training_run_cost(gpu_profile="v100_invalid")
    with pytest.raises(ValueError, match="non-empty"):
        retrain_cadence_matrix(monthly_requests=100_000, cadences_per_year=[])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("estimate_training_run_cost", {"model_params_billions": 7.0})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
