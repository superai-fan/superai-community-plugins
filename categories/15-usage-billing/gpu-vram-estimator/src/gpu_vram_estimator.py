"""LLM GPU VRAM & Quantization Estimator (superai-gpu-vram-estimator).

Pure Python 3.12 stdlib MCP plugin estimating model weight, KV-cache, and
activation VRAM across quantization precisions, sizing tensor-parallel GPU
topologies, and comparing hourly/monthly cloud GPU costs.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-gpu-vram-estimator"

BYTES_PER_PARAM: dict[str, float] = {
    "fp32": 4.0,
    "fp16": 2.0,
    "bf16": 2.0,
    "fp8": 1.0,
    "int8": 1.05,
    "int4": 0.56,
    "q4_k_m": 0.60,
    "nf4": 0.55,
}

DEFAULT_GPU_CATALOG: list[dict[str, Any]] = [
    {"sku": "l4-24gb", "vram_gb": 24.0, "hourly_usd": 0.80, "mem_bw_gbps": 300.0, "supports_tp_power2": True},
    {"sku": "a10g-24gb", "vram_gb": 24.0, "hourly_usd": 1.15, "mem_bw_gbps": 600.0, "supports_tp_power2": True},
    {"sku": "l40s-48gb", "vram_gb": 48.0, "hourly_usd": 1.95, "mem_bw_gbps": 864.0, "supports_tp_power2": True},
    {"sku": "a100-40gb", "vram_gb": 40.0, "hourly_usd": 2.20, "mem_bw_gbps": 1555.0, "supports_tp_power2": True},
    {"sku": "a100-80gb", "vram_gb": 80.0, "hourly_usd": 3.20, "mem_bw_gbps": 2039.0, "supports_tp_power2": True},
    {"sku": "h100-80gb", "vram_gb": 80.0, "hourly_usd": 4.50, "mem_bw_gbps": 3350.0, "supports_tp_power2": True},
    {"sku": "h200-141gb", "vram_gb": 141.0, "hourly_usd": 6.20, "mem_bw_gbps": 4800.0, "supports_tp_power2": True},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_vram_footprint",
        "description": (
            "Estimate weight, KV-cache, activation, runtime overhead, and optional "
            "training VRAM for an LLM workload."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "params_billion": {"type": "number", "exclusiveMinimum": 0},
                "quantization": {
                    "type": "string",
                    "enum": ["fp32", "fp16", "bf16", "fp8", "int8", "int4", "q4_k_m", "nf4"],
                    "default": "bf16",
                },
                "kv_cache_dtype": {
                    "type": "string",
                    "enum": ["fp16", "bf16", "fp8", "int8"],
                    "default": "fp16",
                },
                "num_layers": {"type": "integer", "minimum": 1, "default": 32},
                "hidden_size": {"type": "integer", "minimum": 64, "default": 4096},
                "num_attention_heads": {"type": "integer", "minimum": 1, "default": 32},
                "num_kv_heads": {"type": "integer", "minimum": 1},
                "context_length": {"type": "integer", "minimum": 1, "default": 4096},
                "batch_size": {"type": "integer", "minimum": 1, "default": 1},
                "overhead_ratio": {"type": "number", "minimum": 0, "maximum": 0.5, "default": 0.12},
                "mode": {"type": "string", "enum": ["inference", "lora", "full_finetune"], "default": "inference"},
            },
            "required": ["params_billion"],
        },
    },
    {
        "name": "recommend_gpu_topology",
        "description": (
            "Recommend valid tensor-parallel GPU topologies fitting a required "
            "VRAM budget with hourly and monthly cloud cost estimates."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "required_vram_gb": {"type": "number", "exclusiveMinimum": 0},
                "headroom_ratio": {"type": "number", "minimum": 1.0, "default": 1.15},
                "max_gpus": {"type": "integer", "minimum": 1, "default": 16},
                "hours_per_month": {"type": "number", "minimum": 1, "maximum": 744, "default": 730},
                "gpu_catalog": {"type": "array", "items": {"type": "object"}},
                "prefer_min_gpus": {"type": "boolean", "default": False},
            },
            "required": ["required_vram_gb"],
        },
    },
    {
        "name": "compare_quantization_matrix",
        "description": (
            "Compare VRAM footprints, cheapest GPU topology, and monthly savings "
            "across multiple quantization precisions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "params_billion": {"type": "number", "exclusiveMinimum": 0},
                "quantizations": {"type": "array", "items": {"type": "string"}},
                "num_layers": {"type": "integer", "minimum": 1, "default": 32},
                "hidden_size": {"type": "integer", "minimum": 64, "default": 4096},
                "num_attention_heads": {"type": "integer", "minimum": 1, "default": 32},
                "num_kv_heads": {"type": "integer", "minimum": 1},
                "context_length": {"type": "integer", "minimum": 1, "default": 4096},
                "batch_size": {"type": "integer", "minimum": 1, "default": 1},
                "hours_per_month": {"type": "number", "minimum": 1, "maximum": 744, "default": 730},
                "gpu_catalog": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["params_billion"],
        },
    },
    {
        "name": "estimate_max_context_length",
        "description": (
            "Compute the maximum context length that fits in a fixed total GPU "
            "VRAM budget for a given model and batch size."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_vram_gb": {"type": "number", "exclusiveMinimum": 0},
                "params_billion": {"type": "number", "exclusiveMinimum": 0},
                "quantization": {"type": "string", "default": "bf16"},
                "kv_cache_dtype": {"type": "string", "default": "fp16"},
                "num_layers": {"type": "integer", "minimum": 1, "default": 32},
                "hidden_size": {"type": "integer", "minimum": 64, "default": 4096},
                "num_attention_heads": {"type": "integer", "minimum": 1, "default": 32},
                "num_kv_heads": {"type": "integer", "minimum": 1},
                "batch_size": {"type": "integer", "minimum": 1, "default": 1},
                "overhead_ratio": {"type": "number", "minimum": 0, "maximum": 0.5, "default": 0.12},
            },
            "required": ["total_vram_gb", "params_billion"],
        },
    },
]

_GIB = 1024.0 ** 3


def _num(val: Any, name: str, minimum: float | None = None, strictly_positive: bool = False) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if strictly_positive and out <= 0.0:
        raise ValueError(f"Field '{name}' must be > 0.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    return out


def _kv_bytes_per_token(
    num_layers: int,
    hidden_size: int,
    num_attention_heads: int,
    num_kv_heads: int,
    kv_dtype: str,
) -> float:
    if kv_dtype not in {"fp32", "fp16", "bf16", "fp8", "int8"}:
        raise ValueError(f"Unsupported kv_cache_dtype: {kv_dtype!r}.")
    head_dim = hidden_size / num_attention_heads
    dtype_bytes = 4.0 if kv_dtype == "fp32" else (2.0 if kv_dtype in {"fp16", "bf16"} else 1.0)
    # 2 tensors per layer: K and V.
    return 2.0 * num_layers * num_kv_heads * head_dim * dtype_bytes


def estimate_vram_footprint(
    params_billion: float,
    quantization: str = "bf16",
    kv_cache_dtype: str = "fp16",
    num_layers: int = 32,
    hidden_size: int = 4096,
    num_attention_heads: int = 32,
    num_kv_heads: int | None = None,
    context_length: int = 4096,
    batch_size: int = 1,
    overhead_ratio: float = 0.12,
    mode: str = "inference",
) -> dict[str, Any]:
    """Estimate total GPU VRAM breakdown for inference or fine-tuning."""
    params_b = _num(params_billion, "params_billion", strictly_positive=True)
    quant = quantization.lower().strip()
    if quant not in BYTES_PER_PARAM:
        raise ValueError(f"Unsupported quantization format: {quantization!r}.")
    if mode not in {"inference", "lora", "full_finetune"}:
        raise ValueError(f"Unsupported mode: {mode!r}.")
    if num_layers < 1 or hidden_size < 64 or num_attention_heads < 1:
        raise ValueError("Model geometry parameters must be positive.")
    kv_heads = int(num_kv_heads) if num_kv_heads is not None else int(num_attention_heads)
    if kv_heads < 1 or kv_heads > num_attention_heads:
        raise ValueError("'num_kv_heads' must be between 1 and num_attention_heads.")
    if context_length < 1 or batch_size < 1:
        raise ValueError("'context_length' and 'batch_size' must be >= 1.")
    overhead = _num(overhead_ratio, "overhead_ratio", minimum=0.0)
    if overhead > 0.5:
        raise ValueError("'overhead_ratio' must be <= 0.5.")

    total_params = params_b * 1_000_000_000.0
    weights_gb = (total_params * BYTES_PER_PARAM[quant]) / _GIB

    kv_per_tok = _kv_bytes_per_token(num_layers, hidden_size, num_attention_heads, kv_heads, kv_cache_dtype.lower())
    kv_cache_gb = (kv_per_tok * context_length * batch_size) / _GIB

    # Approximate peak activation buffer for prefill/forward pass.
    act_factor = 2.0 if mode == "inference" else 10.0
    activation_bytes = act_factor * batch_size * min(context_length, 8192) * hidden_size * 2.0
    if mode != "inference":
        activation_bytes *= max(1.0, num_layers / 16.0)
    activations_gb = activation_bytes / _GIB

    gradients_gb = 0.0
    optimizer_gb = 0.0
    if mode == "full_finetune":
        gradients_gb = (total_params * 2.0) / _GIB
        optimizer_gb = (total_params * 8.0) / _GIB  # AdamW FP32 moments
    elif mode == "lora":
        trainable_params = total_params * 0.02
        gradients_gb = (trainable_params * 2.0) / _GIB
        optimizer_gb = (trainable_params * 8.0) / _GIB

    subtotal_gb = weights_gb + kv_cache_gb + activations_gb + gradients_gb + optimizer_gb
    overhead_gb = max(0.75, subtotal_gb * overhead)
    total_gb = subtotal_gb + overhead_gb

    return {
        "plugin_id": PLUGIN_ID,
        "params_billion": params_b,
        "quantization": quant,
        "kv_cache_dtype": kv_cache_dtype.lower(),
        "mode": mode,
        "weights_gb": round(weights_gb, 3),
        "kv_cache_gb": round(kv_cache_gb, 3),
        "activations_gb": round(activations_gb, 3),
        "gradients_gb": round(gradients_gb, 3),
        "optimizer_states_gb": round(optimizer_gb, 3),
        "runtime_overhead_gb": round(overhead_gb, 3),
        "total_vram_gb": round(total_gb, 3),
        "kv_bytes_per_token": round(kv_per_tok, 2),
        "gqa_ratio": round(num_attention_heads / kv_heads, 2),
    }


def _valid_tp_counts(max_gpus: int) -> list[int]:
    counts: list[int] = []
    n = 1
    while n <= max_gpus:
        counts.append(n)
        n *= 2
    return counts or [1]


def recommend_gpu_topology(
    required_vram_gb: float,
    headroom_ratio: float = 1.15,
    max_gpus: int = 16,
    hours_per_month: float = 730.0,
    gpu_catalog: list[dict[str, Any]] | None = None,
    prefer_min_gpus: bool = False,
) -> dict[str, Any]:
    """Recommend tensor-parallel GPU topologies with cost comparison."""
    req_gb = _num(required_vram_gb, "required_vram_gb", strictly_positive=True)
    headroom = _num(headroom_ratio, "headroom_ratio", minimum=1.0)
    hours = _num(hours_per_month, "hours_per_month", minimum=1.0)
    if max_gpus < 1:
        raise ValueError("'max_gpus' must be >= 1.")

    target_gb = req_gb * headroom
    catalog = gpu_catalog if gpu_catalog else DEFAULT_GPU_CATALOG
    tp_counts = _valid_tp_counts(int(max_gpus))

    candidates: list[dict[str, Any]] = []
    for gpu in catalog:
        sku = str(gpu["sku"])
        unit_vram = _num(gpu["vram_gb"], f"{sku}.vram_gb", strictly_positive=True)
        hourly = _num(gpu["hourly_usd"], f"{sku}.hourly_usd", minimum=0.0)
        mem_bw = _num(gpu.get("mem_bw_gbps", 0.0), f"{sku}.mem_bw_gbps", minimum=0.0)

        for count in tp_counts:
            total_vram = unit_vram * count
            if total_vram >= target_gb:
                total_hourly = hourly * count
                utilization_pct = (req_gb / total_vram) * 100.0
                candidates.append(
                    {
                        "sku": sku,
                        "gpu_count": count,
                        "tensor_parallel": count,
                        "unit_vram_gb": unit_vram,
                        "total_vram_gb": round(total_vram, 2),
                        "spare_vram_gb": round(total_vram - req_gb, 2),
                        "vram_utilization_pct": round(utilization_pct, 2),
                        "aggregate_bw_gbps": round(mem_bw * count, 1),
                        "hourly_cost_usd": round(total_hourly, 4),
                        "monthly_cost_usd": round(total_hourly * hours, 2),
                    }
                )
                break

    if prefer_min_gpus:
        candidates.sort(key=lambda item: (item["gpu_count"], item["hourly_cost_usd"]))
    else:
        candidates.sort(key=lambda item: (item["hourly_cost_usd"], item["gpu_count"]))

    return {
        "plugin_id": PLUGIN_ID,
        "required_vram_gb": round(req_gb, 3),
        "target_vram_with_headroom_gb": round(target_gb, 3),
        "recommended": candidates[0] if candidates else None,
        "candidates": candidates,
    }


def compare_quantization_matrix(
    params_billion: float,
    quantizations: list[str] | None = None,
    num_layers: int = 32,
    hidden_size: int = 4096,
    num_attention_heads: int = 32,
    num_kv_heads: int | None = None,
    context_length: int = 4096,
    batch_size: int = 1,
    hours_per_month: float = 730.0,
    gpu_catalog: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compare VRAM and cheapest cloud GPU cost across quantization formats."""
    formats = quantizations if quantizations else ["fp16", "fp8", "int8", "int4"]
    if not formats:
        raise ValueError("'quantizations' must be a non-empty list.")

    rows: list[dict[str, Any]] = []
    baseline_cost: float | None = None
    baseline_vram: float | None = None

    for q in formats:
        kv_dtype = "fp8" if q.lower() == "fp8" else "fp16"
        fp = estimate_vram_footprint(
            params_billion=params_billion,
            quantization=q,
            kv_cache_dtype=kv_dtype,
            num_layers=num_layers,
            hidden_size=hidden_size,
            num_attention_heads=num_attention_heads,
            num_kv_heads=num_kv_heads,
            context_length=context_length,
            batch_size=batch_size,
        )
        topo = recommend_gpu_topology(
            required_vram_gb=fp["total_vram_gb"],
            hours_per_month=hours_per_month,
            gpu_catalog=gpu_catalog,
        )
        best = topo["recommended"]
        monthly = best["monthly_cost_usd"] if best else None
        if baseline_vram is None:
            baseline_vram = fp["total_vram_gb"]
        if baseline_cost is None and monthly is not None:
            baseline_cost = monthly

        vram_reduction_pct = (
            ((baseline_vram - fp["total_vram_gb"]) / baseline_vram) * 100.0
            if baseline_vram and baseline_vram > 0
            else 0.0
        )
        cost_savings_pct = (
            ((baseline_cost - monthly) / baseline_cost) * 100.0
            if baseline_cost and monthly is not None and baseline_cost > 0
            else 0.0
        )
        rows.append(
            {
                "quantization": q.lower(),
                "total_vram_gb": fp["total_vram_gb"],
                "weights_gb": fp["weights_gb"],
                "kv_cache_gb": fp["kv_cache_gb"],
                "vram_reduction_vs_first_pct": round(vram_reduction_pct, 2),
                "cheapest_topology": f"{best['gpu_count']}x {best['sku']}" if best else None,
                "hourly_cost_usd": best["hourly_cost_usd"] if best else None,
                "monthly_cost_usd": monthly,
                "cost_savings_vs_first_pct": round(cost_savings_pct, 2),
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "params_billion": params_billion,
        "context_length": context_length,
        "batch_size": batch_size,
        "matrix": rows,
    }


def estimate_max_context_length(
    total_vram_gb: float,
    params_billion: float,
    quantization: str = "bf16",
    kv_cache_dtype: str = "fp16",
    num_layers: int = 32,
    hidden_size: int = 4096,
    num_attention_heads: int = 32,
    num_kv_heads: int | None = None,
    batch_size: int = 1,
    overhead_ratio: float = 0.12,
) -> dict[str, Any]:
    """Solve maximum context length fitting inside total_vram_gb."""
    budget_gb = _num(total_vram_gb, "total_vram_gb", strictly_positive=True)
    base = estimate_vram_footprint(
        params_billion=params_billion,
        quantization=quantization,
        kv_cache_dtype=kv_cache_dtype,
        num_layers=num_layers,
        hidden_size=hidden_size,
        num_attention_heads=num_attention_heads,
        num_kv_heads=num_kv_heads,
        context_length=1,
        batch_size=batch_size,
        overhead_ratio=overhead_ratio,
    )
    usable_gb = budget_gb / (1.0 + overhead_ratio)
    fixed_gb = base["weights_gb"] + base["activations_gb"]
    remaining_gb = usable_gb - fixed_gb
    kv_gb_per_tok = (base["kv_bytes_per_token"] * batch_size) / _GIB
    if remaining_gb <= 0.0 or kv_gb_per_tok <= 0.0:
        max_ctx = 0
    else:
        max_ctx = int(math.floor(remaining_gb / kv_gb_per_tok))

    return {
        "plugin_id": PLUGIN_ID,
        "total_vram_gb": round(budget_gb, 3),
        "usable_vram_gb": round(usable_gb, 3),
        "weights_plus_activations_gb": round(fixed_gb, 3),
        "kv_budget_gb": round(max(0.0, remaining_gb), 3),
        "batch_size": batch_size,
        "max_context_length": max_ctx,
        "fits": max_ctx > 0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "estimate_vram_footprint":
        return estimate_vram_footprint(
            params_billion=args.get("params_billion", 0),
            quantization=args.get("quantization", "bf16"),
            kv_cache_dtype=args.get("kv_cache_dtype", "fp16"),
            num_layers=int(args.get("num_layers", 32)),
            hidden_size=int(args.get("hidden_size", 4096)),
            num_attention_heads=int(args.get("num_attention_heads", 32)),
            num_kv_heads=args.get("num_kv_heads"),
            context_length=int(args.get("context_length", 4096)),
            batch_size=int(args.get("batch_size", 1)),
            overhead_ratio=float(args.get("overhead_ratio", 0.12)),
            mode=args.get("mode", "inference"),
        )
    if name == "recommend_gpu_topology":
        return recommend_gpu_topology(
            required_vram_gb=args.get("required_vram_gb", 0),
            headroom_ratio=float(args.get("headroom_ratio", 1.15)),
            max_gpus=int(args.get("max_gpus", 16)),
            hours_per_month=float(args.get("hours_per_month", 730.0)),
            gpu_catalog=args.get("gpu_catalog"),
            prefer_min_gpus=bool(args.get("prefer_min_gpus", False)),
        )
    if name == "compare_quantization_matrix":
        return compare_quantization_matrix(
            params_billion=args.get("params_billion", 0),
            quantizations=args.get("quantizations"),
            num_layers=int(args.get("num_layers", 32)),
            hidden_size=int(args.get("hidden_size", 4096)),
            num_attention_heads=int(args.get("num_attention_heads", 32)),
            num_kv_heads=args.get("num_kv_heads"),
            context_length=int(args.get("context_length", 4096)),
            batch_size=int(args.get("batch_size", 1)),
            hours_per_month=float(args.get("hours_per_month", 730.0)),
            gpu_catalog=args.get("gpu_catalog"),
        )
    if name == "estimate_max_context_length":
        return estimate_max_context_length(
            total_vram_gb=args.get("total_vram_gb", 0),
            params_billion=args.get("params_billion", 0),
            quantization=args.get("quantization", "bf16"),
            kv_cache_dtype=args.get("kv_cache_dtype", "fp16"),
            num_layers=int(args.get("num_layers", 32)),
            hidden_size=int(args.get("hidden_size", 4096)),
            num_attention_heads=int(args.get("num_attention_heads", 32)),
            num_kv_heads=args.get("num_kv_heads"),
            batch_size=int(args.get("batch_size", 1)),
            overhead_ratio=float(args.get("overhead_ratio", 0.12)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="LLM GPU VRAM & Quantization Estimator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
