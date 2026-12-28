"""LoRA / Full Fine-Tune vs Prompting TCO (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-gpu-finetune-cost"

METHODS = ("lora", "full")

# Reference GPU specs: hourly cost USD, VRAM GB, effective training throughput (tokens/sec for 8B baseline)
GPU_PROFILES: dict[str, dict[str, float]] = {
    "a100_80g": {"hourly_usd": 2.20, "vram_gb": 80.0, "base_tps_8b": 4200.0},
    "h100_80g": {"hourly_usd": 3.80, "vram_gb": 80.0, "base_tps_8b": 9800.0},
    "l40s_48g": {"hourly_usd": 1.35, "vram_gb": 48.0, "base_tps_8b": 2900.0},
}


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_positive(value: Any, field: str) -> float:
    num = _require_non_negative(value, field)
    if num <= 0.0:
        raise ValueError(f"{field} must be > 0")
    return num


def _require_positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{field} must be a positive integer")
    return value


def estimate_training_run_cost(
    model_params_billions: float = 8.0,
    dataset_tokens_millions: float = 5.0,
    epochs: int = 3,
    method: str = "lora",
    gpu_profile: str = "a100_80g",
    custom_gpu_hourly_usd: float | None = None,
    checkpoint_storage_usd: float = 15.0,
) -> dict[str, Any]:
    """Estimate GPU count, training duration, and USD cost for one training run."""
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}")
    if gpu_profile not in GPU_PROFILES:
        raise ValueError(f"gpu_profile must be one of {tuple(GPU_PROFILES.keys())}")
    params_b = _require_positive(model_params_billions, "model_params_billions")
    ds_m = _require_positive(dataset_tokens_millions, "dataset_tokens_millions")
    ep = _require_positive_int(epochs, "epochs")
    storage = _require_non_negative(checkpoint_storage_usd, "checkpoint_storage_usd")

    spec = GPU_PROFILES[gpu_profile]
    hourly_usd = (
        _require_positive(custom_gpu_hourly_usd, "custom_gpu_hourly_usd")
        if custom_gpu_hourly_usd is not None
        else spec["hourly_usd"]
    )

    # Approximate VRAM footprint: ~2.6 GB/B for bf16 LoRA vs ~16 GB/B for full AdamW bf16
    vram_needed_gb = params_b * (2.6 if method == "lora" else 16.0) + 8.0
    gpu_count = max(1, math.ceil(vram_needed_gb / (spec["vram_gb"] * 0.85)))
    # LoRA reduces backward FLOPs roughly 1.35x vs full fine-tune
    method_speedup = 1.35 if method == "lora" else 1.0
    # Compute scales ~inversely with model size relative to 8B reference; parallel scaling ~0.82 efficiency
    tps_per_gpu = spec["base_tps_8b"] * (8.0 / params_b) * method_speedup
    cluster_tps = tps_per_gpu * (1.0 + 0.82 * (gpu_count - 1))
    total_tokens = ds_m * 1_000_000.0 * ep
    training_hours = max(0.25, total_tokens / cluster_tps / 3600.0)
    compute_usd = training_hours * gpu_count * hourly_usd
    total_run_usd = compute_usd + storage

    return {
        "plugin_id": PLUGIN_ID,
        "method": method,
        "gpu_profile": gpu_profile,
        "model_params_billions": params_b,
        "vram_estimated_gb": round(vram_needed_gb, 1),
        "gpu_count": gpu_count,
        "training_hours": round(training_hours, 2),
        "gpu_hourly_usd": round(hourly_usd, 2),
        "compute_cost_usd": round(compute_usd, 2),
        "checkpoint_storage_usd": round(storage, 2),
        "total_run_cost_usd": round(total_run_usd, 2),
    }


def _monthly_api_cost(
    monthly_requests: float,
    in_tokens: float,
    out_tokens: float,
    in_price_1m: float,
    out_price_1m: float,
) -> float:
    return (monthly_requests * in_tokens / 1_000_000.0) * in_price_1m + (
        monthly_requests * out_tokens / 1_000_000.0
    ) * out_price_1m


def compare_finetune_tco(
    monthly_requests: float,
    prompt_input_tokens: float = 1500.0,
    finetune_input_tokens: float = 300.0,
    avg_output_tokens: float = 250.0,
    prompt_api_input_per_1m: float = 5.0,
    prompt_api_output_per_1m: float = 15.0,
    finetune_input_per_1m: float = 0.30,
    finetune_output_per_1m: float = 0.60,
    dedicated_hosting_monthly_usd: float = 800.0,
    use_dedicated_hosting: bool = True,
    model_params_billions: float = 8.0,
    dataset_tokens_millions: float = 5.0,
    epochs: int = 3,
    gpu_profile: str = "a100_80g",
    data_prep_cost_usd: float = 1500.0,
    retrains_per_year: int = 6,
    horizon_months: int = 12,
    monthly_ops_usd: float = 250.0,
) -> dict[str, Any]:
    """Compare multi-month TCO of prompt API vs LoRA and full fine-tuning."""
    reqs = _require_non_negative(monthly_requests, "monthly_requests")
    p_in = _require_non_negative(prompt_input_tokens, "prompt_input_tokens")
    f_in = _require_non_negative(finetune_input_tokens, "finetune_input_tokens")
    out_tok = _require_non_negative(avg_output_tokens, "avg_output_tokens")
    p_in_p = _require_non_negative(prompt_api_input_per_1m, "prompt_api_input_per_1m")
    p_out_p = _require_non_negative(prompt_api_output_per_1m, "prompt_api_output_per_1m")
    f_in_p = _require_non_negative(finetune_input_per_1m, "finetune_input_per_1m")
    f_out_p = _require_non_negative(finetune_output_per_1m, "finetune_output_per_1m")
    hosting_m = _require_non_negative(dedicated_hosting_monthly_usd, "dedicated_hosting_monthly_usd")
    data_prep = _require_non_negative(data_prep_cost_usd, "data_prep_cost_usd")
    retrains = _require_non_negative(retrains_per_year, "retrains_per_year")
    horizon = _require_positive_int(horizon_months, "horizon_months")
    ops_m = _require_non_negative(monthly_ops_usd, "monthly_ops_usd")

    api_monthly = _monthly_api_cost(reqs, p_in, out_tok, p_in_p, p_out_p)
    api_total = api_monthly * horizon
    retrain_runs = max(1.0, 1.0 + retrains * (horizon / 12.0))

    options: list[dict[str, Any]] = [
        {
            "strategy": "prompt_api",
            "upfront_and_training_usd": 0.0,
            "monthly_inference_usd": round(api_monthly, 2),
            "monthly_ops_and_hosting_usd": 0.0,
            "horizon_tco_usd": round(api_total, 2),
            "monthly_avg_tco_usd": round(api_total / horizon, 2),
            "savings_vs_api_usd": 0.0,
            "savings_vs_api_pct": 0.0,
        }
    ]

    for method in METHODS:
        run_est = estimate_training_run_cost(
            model_params_billions=model_params_billions,
            dataset_tokens_millions=dataset_tokens_millions,
            epochs=epochs,
            method=method,
            gpu_profile=gpu_profile,
        )
        # Full fine-tune requires slightly more curation/QA effort than LoRA
        prep = data_prep * (1.0 if method == "lora" else 1.25)
        train_total = prep + run_est["total_run_cost_usd"] * retrain_runs
        if use_dedicated_hosting:
            inf_monthly = 0.0
            fixed_monthly = hosting_m + ops_m
        else:
            inf_monthly = _monthly_api_cost(reqs, f_in, out_tok, f_in_p, f_out_p)
            fixed_monthly = ops_m
        total_tco = train_total + (inf_monthly + fixed_monthly) * horizon
        savings = api_total - total_tco
        savings_pct = round((savings / api_total) * 100.0, 2) if api_total > 0.0 else 0.0
        options.append(
            {
                "strategy": f"{method}_finetune",
                "run_cost_usd": run_est["total_run_cost_usd"],
                "gpu_count": run_est["gpu_count"],
                "retrain_runs": round(retrain_runs, 2),
                "upfront_and_training_usd": round(train_total, 2),
                "monthly_inference_usd": round(inf_monthly, 2),
                "monthly_ops_and_hosting_usd": round(fixed_monthly, 2),
                "horizon_tco_usd": round(total_tco, 2),
                "monthly_avg_tco_usd": round(total_tco / horizon, 2),
                "savings_vs_api_usd": round(savings, 2),
                "savings_vs_api_pct": savings_pct,
            }
        )

    winner = min(options, key=lambda o: o["horizon_tco_usd"])
    return {
        "plugin_id": PLUGIN_ID,
        "horizon_months": horizon,
        "recommended_strategy": winner["strategy"],
        "max_savings_usd": winner["savings_vs_api_usd"],
        "options": options,
    }


def find_breakeven_volume(
    prompt_input_tokens: float = 1500.0,
    finetune_input_tokens: float = 300.0,
    avg_output_tokens: float = 250.0,
    prompt_api_input_per_1m: float = 5.0,
    prompt_api_output_per_1m: float = 15.0,
    finetune_input_per_1m: float = 0.30,
    finetune_output_per_1m: float = 0.60,
    dedicated_hosting_monthly_usd: float = 800.0,
    use_dedicated_hosting: bool = True,
    method: str = "lora",
    model_params_billions: float = 8.0,
    dataset_tokens_millions: float = 5.0,
    epochs: int = 3,
    gpu_profile: str = "a100_80g",
    data_prep_cost_usd: float = 1500.0,
    retrains_per_year: int = 6,
    horizon_months: int = 12,
    monthly_ops_usd: float = 250.0,
) -> dict[str, Any]:
    """Solve exact monthly request count where fine-tuning breaks even vs prompting API."""
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}")
    horizon = _require_positive_int(horizon_months, "horizon_months")
    run_est = estimate_training_run_cost(
        model_params_billions=model_params_billions,
        dataset_tokens_millions=dataset_tokens_millions,
        epochs=epochs,
        method=method,
        gpu_profile=gpu_profile,
    )
    prep = _require_non_negative(data_prep_cost_usd, "data_prep_cost_usd") * (1.0 if method == "lora" else 1.25)
    retrains = _require_non_negative(retrains_per_year, "retrains_per_year")
    retrain_runs = max(1.0, 1.0 + retrains * (horizon / 12.0))
    fixed_monthly = (
        (prep + run_est["total_run_cost_usd"] * retrain_runs) / horizon
        + _require_non_negative(monthly_ops_usd, "monthly_ops_usd")
        + (_require_non_negative(dedicated_hosting_monthly_usd, "dedicated_hosting_monthly_usd") if use_dedicated_hosting else 0.0)
    )
    api_per_req = _monthly_api_cost(1.0, prompt_input_tokens, avg_output_tokens, prompt_api_input_per_1m, prompt_api_output_per_1m)
    ft_var_per_req = (
        0.0
        if use_dedicated_hosting
        else _monthly_api_cost(1.0, finetune_input_tokens, avg_output_tokens, finetune_input_per_1m, finetune_output_per_1m)
    )
    marginal_savings_per_req = api_per_req - ft_var_per_req
    if marginal_savings_per_req <= 0.0:
        breakeven_reqs: int | None = None
        breakeven_tokens_m: float | None = None
        reachable = False
    else:
        breakeven_reqs = math.ceil(fixed_monthly / marginal_savings_per_req)
        breakeven_tokens_m = round(breakeven_reqs * (prompt_input_tokens + avg_output_tokens) / 1_000_000.0, 2)
        reachable = True

    return {
        "plugin_id": PLUGIN_ID,
        "method": method,
        "reachable": reachable,
        "amortized_fixed_monthly_usd": round(fixed_monthly, 2),
        "api_cost_per_1k_requests_usd": round(api_per_req * 1000.0, 4),
        "finetune_var_cost_per_1k_requests_usd": round(ft_var_per_req * 1000.0, 4),
        "marginal_savings_per_1k_requests_usd": round(marginal_savings_per_req * 1000.0, 4),
        "breakeven_monthly_requests": breakeven_reqs,
        "breakeven_monthly_api_tokens_millions": breakeven_tokens_m,
    }


def retrain_cadence_matrix(
    monthly_requests: float,
    cadences_per_year: list[int] | None = None,
    prompt_input_tokens: float = 1500.0,
    avg_output_tokens: float = 250.0,
    model_params_billions: float = 8.0,
    dataset_tokens_millions: float = 5.0,
    gpu_profile: str = "a100_80g",
    horizon_months: int = 12,
) -> dict[str, Any]:
    """Evaluate how retraining frequency shifts LoRA vs full fine-tune vs API TCO."""
    if cadences_per_year is None:
        cadences = [2, 4, 12, 24]
    else:
        if not isinstance(cadences_per_year, list) or not cadences_per_year:
            raise ValueError("cadences_per_year must be a non-empty list")
        cadences = [_require_positive_int(c, "cadences_per_year[]") for c in cadences_per_year]

    rows: list[dict[str, Any]] = []
    for cadence in cadences:
        res = compare_finetune_tco(
            monthly_requests=monthly_requests,
            prompt_input_tokens=prompt_input_tokens,
            avg_output_tokens=avg_output_tokens,
            model_params_billions=model_params_billions,
            dataset_tokens_millions=dataset_tokens_millions,
            gpu_profile=gpu_profile,
            retrains_per_year=cadence,
            horizon_months=horizon_months,
        )
        by_s = {o["strategy"]: o for o in res["options"]}
        rows.append(
            {
                "retrains_per_year": cadence,
                "prompt_api_tco_usd": by_s["prompt_api"]["horizon_tco_usd"],
                "lora_tco_usd": by_s["lora_finetune"]["horizon_tco_usd"],
                "full_tco_usd": by_s["full_finetune"]["horizon_tco_usd"],
                "recommended_strategy": res["recommended_strategy"],
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "monthly_requests": monthly_requests,
        "horizon_months": horizon_months,
        "scenarios": rows,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_finetune_tco",
        "description": "Compare multi-month TCO of prompt API vs LoRA and full fine-tuning.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_requests"],
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "prompt_input_tokens": {"type": "number", "default": 1500.0},
                "finetune_input_tokens": {"type": "number", "default": 300.0},
                "avg_output_tokens": {"type": "number", "default": 250.0},
                "model_params_billions": {"type": "number", "default": 8.0},
                "dataset_tokens_millions": {"type": "number", "default": 5.0},
                "gpu_profile": {"type": "string", "enum": list(GPU_PROFILES.keys()), "default": "a100_80g"},
                "retrains_per_year": {"type": "integer", "default": 6},
                "horizon_months": {"type": "integer", "default": 12},
            },
        },
    },
    {
        "name": "estimate_training_run_cost",
        "description": "Estimate GPU count, training duration, and USD cost for one LoRA or full run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_params_billions": {"type": "number", "default": 8.0},
                "dataset_tokens_millions": {"type": "number", "default": 5.0},
                "epochs": {"type": "integer", "default": 3},
                "method": {"type": "string", "enum": list(METHODS), "default": "lora"},
                "gpu_profile": {"type": "string", "enum": list(GPU_PROFILES.keys()), "default": "a100_80g"},
            },
        },
    },
    {
        "name": "find_breakeven_volume",
        "description": "Solve monthly request volume where fine-tuning breaks even against prompt API.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "method": {"type": "string", "enum": list(METHODS), "default": "lora"},
                "prompt_input_tokens": {"type": "number", "default": 1500.0},
                "avg_output_tokens": {"type": "number", "default": 250.0},
                "model_params_billions": {"type": "number", "default": 8.0},
                "dataset_tokens_millions": {"type": "number", "default": 5.0},
                "use_dedicated_hosting": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "retrain_cadence_matrix",
        "description": "Sweep retraining frequencies to assess sensitivity of fine-tune TCO.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_requests"],
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "cadences_per_year": {"type": "array", "items": {"type": "integer"}},
                "horizon_months": {"type": "integer", "default": 12},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the fine-tuning TCO calculator."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "compare_finetune_tco":
        return compare_finetune_tco(**args)
    if name == "estimate_training_run_cost":
        return estimate_training_run_cost(**args)
    if name == "find_breakeven_volume":
        return find_breakeven_volume(**args)
    if name == "retrain_cadence_matrix":
        return retrain_cadence_matrix(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="LoRA / Full Fine-Tune vs Prompting TCO")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
