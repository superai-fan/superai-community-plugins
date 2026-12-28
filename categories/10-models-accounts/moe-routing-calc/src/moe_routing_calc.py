"""Offline analytical Mixture-of-Experts (MoE) routing and sizing calculator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-moe-routing-calc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_active_params",
        "description": "Compute total vs active parameters per token, sparsity ratio, and layer breakdown.",
        "inputSchema": {
            "type": "object",
            "required": ["num_layers", "hidden_dim", "ffn_dim", "num_experts", "top_k"],
            "properties": {
                "num_layers": {"type": "integer"},
                "hidden_dim": {"type": "integer"},
                "ffn_dim": {"type": "integer"},
                "num_experts": {"type": "integer"},
                "top_k": {"type": "integer"},
                "shared_experts": {"type": "integer", "default": 0},
                "swiglu": {"type": "boolean", "default": True},
                "vocab_size": {"type": "integer", "default": 32000},
                "moe_layer_ratio": {"type": "number", "default": 1.0},
            },
        },
    },
    {
        "name": "calc_load_balance",
        "description": "Compute Switch auxiliary load-balance loss, entropy, CV, and Gini imbalance.",
        "inputSchema": {
            "type": "object",
            "required": ["token_fractions", "prob_means"],
            "properties": {
                "token_fractions": {"type": "array", "items": {"type": "number"}},
                "prob_means": {"type": "array", "items": {"type": "number"}},
                "alpha_coeff": {"type": "number", "default": 0.01},
            },
        },
    },
    {
        "name": "simulate_capacity_factor",
        "description": "Measure expert overflow token-drop rates and wasted buffer padding under capacity factors.",
        "inputSchema": {
            "type": "object",
            "required": ["expert_counts", "top_k", "total_tokens"],
            "properties": {
                "expert_counts": {"type": "array", "items": {"type": "integer"}},
                "top_k": {"type": "integer"},
                "total_tokens": {"type": "integer"},
                "capacity_factor": {"type": "number", "default": 1.25},
                "sweep_factors": {"type": "array", "items": {"type": "number"}},
            },
        },
    },
    {
        "name": "estimate_moe_bandwidth",
        "description": "Estimate total memory footprint, active bytes read per decode step, and bandwidth time.",
        "inputSchema": {
            "type": "object",
            "required": ["total_params_b", "active_params_b"],
            "properties": {
                "total_params_b": {"type": "number"},
                "active_params_b": {"type": "number"},
                "dtype_bytes": {"type": "number", "default": 2.0},
                "batch_size": {"type": "integer", "default": 1},
                "num_experts": {"type": "integer", "default": 8},
                "top_k": {"type": "integer", "default": 2},
                "hbm_bandwidth_gbps": {"type": "number", "default": 3350.0},
            },
        },
    },
]


def _gini(values: list[float]) -> float:
    n = len(values)
    total = sum(values)
    if n == 0 or total <= 0:
        return 0.0
    ordered = sorted(values)
    weighted = sum((i + 1) * val for i, val in enumerate(ordered))
    return (2.0 * weighted) / (n * total) - (n + 1.0) / n


def _tool_calc_active_params(args: dict[str, Any]) -> dict[str, Any]:
    layers = int(args["num_layers"])
    hidden = int(args["hidden_dim"])
    ffn = int(args["ffn_dim"])
    experts = int(args["num_experts"])
    top_k = int(args["top_k"])
    shared = max(0, int(args.get("shared_experts", 0)))
    swiglu = bool(args.get("swiglu", True))
    vocab = max(0, int(args.get("vocab_size", 32000)))
    moe_ratio = float(args.get("moe_layer_ratio", 1.0))

    if layers < 1 or hidden < 1 or ffn < 1 or experts < 1 or top_k < 1:
        raise ValueError("num_layers, hidden_dim, ffn_dim, num_experts, and top_k must be >= 1.")
    if top_k > experts:
        raise ValueError("top_k cannot exceed num_experts.")
    if not 0.0 <= moe_ratio <= 1.0:
        raise ValueError("moe_layer_ratio must be within [0, 1].")

    moe_layers = int(round(layers * moe_ratio))
    dense_layers = layers - moe_layers
    matrices = 3 if swiglu else 2
    expert_params = matrices * hidden * ffn
    attn_params = 4 * hidden * hidden
    router_params = hidden * experts

    emb_params = vocab * hidden
    dense_total = dense_layers * (attn_params + expert_params)
    moe_total = moe_layers * (attn_params + router_params + (experts + shared) * expert_params)
    moe_active = moe_layers * (attn_params + router_params + (top_k + shared) * expert_params)

    total_params = emb_params + dense_total + moe_total
    active_params = emb_params + dense_total + moe_active
    active_ratio = active_params / total_params if total_params > 0 else 1.0

    return {
        "moe_layers": moe_layers,
        "dense_layers": dense_layers,
        "params_per_expert_m": round(expert_params / 1e6, 2),
        "total_params_b": round(total_params / 1e9, 4),
        "active_params_b": round(active_params / 1e9, 4),
        "active_fraction": round(active_ratio, 4),
        "sparsity_ratio": round(1.0 - active_ratio, 4),
        "flops_per_token_g": round((2.0 * active_params) / 1e9, 4),
    }


def _tool_calc_load_balance(args: dict[str, Any]) -> dict[str, Any]:
    fracs_raw = args.get("token_fractions")
    probs_raw = args.get("prob_means")
    alpha = float(args.get("alpha_coeff", 0.01))
    if not isinstance(fracs_raw, list) or not isinstance(probs_raw, list) or not fracs_raw:
        raise ValueError("'token_fractions' and 'prob_means' must be non-empty arrays.")
    if len(fracs_raw) != len(probs_raw):
        raise ValueError("'token_fractions' and 'prob_means' must have equal length.")

    fracs = [max(0.0, float(v)) for v in fracs_raw]
    probs = [max(0.0, float(v)) for v in probs_raw]
    n_exp = len(fracs)
    f_sum = sum(fracs)
    p_sum = sum(probs)
    if f_sum <= 0 or p_sum <= 0:
        raise ValueError("Routing distributions must have positive sums.")
    fracs = [v / f_sum for v in fracs]
    probs = [v / p_sum for v in probs]

    dot = sum(f * p for f, p in zip(fracs, probs))
    raw_aux = n_exp * dot
    scaled_aux = alpha * raw_aux
    ideal = 1.0 / n_exp
    mean_f = ideal
    var_f = sum((f - mean_f) ** 2 for f in fracs) / n_exp
    cv = math.sqrt(var_f) / mean_f if mean_f > 0 else 0.0
    entropy = -sum(f * math.log(f) for f in fracs if f > 0)
    max_ent = math.log(n_exp) if n_exp > 1 else 1.0
    norm_entropy = (entropy / max_ent) if max_ent > 0 else 1.0
    max_over_mean = max(fracs) / ideal if ideal > 0 else 1.0
    gini = _gini(fracs)

    return {
        "num_experts": n_exp,
        "aux_loss_raw": round(raw_aux, 5),
        "aux_loss": round(scaled_aux, 6),
        "max_to_mean_ratio": round(max_over_mean, 4),
        "coefficient_of_variation": round(cv, 4),
        "gini_imbalance": round(gini, 4),
        "normalized_entropy": round(norm_entropy, 4),
        "balanced": max_over_mean <= 1.25 and gini <= 0.15,
    }


def _eval_capacity(counts: list[int], total_tokens: int, top_k: int, factor: float) -> dict[str, Any]:
    if factor <= 0:
        raise ValueError("capacity_factor must be > 0.")
    n_exp = len(counts)
    cap = max(1, int(math.ceil((total_tokens * top_k / n_exp) * factor)))
    total_assign = sum(counts)
    dropped = sum(max(0, c - cap) for c in counts)
    used = sum(min(c, cap) for c in counts)
    slots = cap * n_exp
    return {
        "capacity_factor": round(factor, 3),
        "capacity_per_expert": cap,
        "total_slots": slots,
        "total_assignments": total_assign,
        "kept_assignments": used,
        "dropped_assignments": dropped,
        "drop_rate": round(dropped / total_assign, 4) if total_assign > 0 else 0.0,
        "slot_utilization": round(used / slots, 4) if slots > 0 else 0.0,
        "padding_waste_rate": round((slots - used) / slots, 4) if slots > 0 else 0.0,
    }


def _tool_simulate_capacity_factor(args: dict[str, Any]) -> dict[str, Any]:
    raw_counts = args.get("expert_counts")
    if not isinstance(raw_counts, list) or not raw_counts:
        raise ValueError("'expert_counts' must be a non-empty array of integers.")
    counts = [max(0, int(c)) for c in raw_counts]
    top_k = int(args["top_k"])
    total_tokens = int(args["total_tokens"])
    if top_k < 1 or total_tokens < 1:
        raise ValueError("'top_k' and 'total_tokens' must be >= 1.")

    primary_cf = float(args.get("capacity_factor", 1.25))
    primary = _eval_capacity(counts, total_tokens, top_k, primary_cf)
    sweep_raw = args.get("sweep_factors")
    sweep = [_eval_capacity(counts, total_tokens, top_k, float(f)) for f in sweep_raw] if isinstance(sweep_raw, list) else []
    return {**primary, "sweep": sweep}


def _tool_estimate_moe_bandwidth(args: dict[str, Any]) -> dict[str, Any]:
    total_b = float(args["total_params_b"])
    active_b = float(args["active_params_b"])
    dtype_bytes = float(args.get("dtype_bytes", 2.0))
    batch = max(1, int(args.get("batch_size", 1)))
    experts = max(1, int(args.get("num_experts", 8)))
    top_k = max(1, min(experts, int(args.get("top_k", 2))))
    hbm_gbps = float(args.get("hbm_bandwidth_gbps", 3350.0))

    if total_b <= 0 or active_b <= 0 or active_b > total_b or dtype_bytes <= 0 or hbm_gbps <= 0:
        raise ValueError("Invalid parameter counts, dtype_bytes, or hbm_bandwidth_gbps.")

    total_mem_gb = total_b * dtype_bytes
    routed_b = max(0.0, total_b - active_b)
    # Probability an expert is touched at least once across batch*top_k draws (coupon approximation)
    prob_miss = ((experts - top_k) / experts) ** batch if experts > top_k else 0.0
    expected_touched_frac = 1.0 - prob_miss
    effective_read_b = active_b + routed_b * expected_touched_frac * (experts - top_k) / experts
    effective_read_b = min(total_b, max(active_b, effective_read_b))
    bytes_read_gb = effective_read_b * dtype_bytes
    step_ms = (bytes_read_gb / hbm_gbps) * 1000.0
    step_flops_g = 2.0 * active_b * batch
    arith_intensity = step_flops_g / bytes_read_gb if bytes_read_gb > 0 else 0.0

    return {
        "total_weight_memory_gb": round(total_mem_gb, 3),
        "expected_experts_touched_fraction": round(expected_touched_frac, 4),
        "effective_params_read_b": round(effective_read_b, 4),
        "bytes_read_per_step_gb": round(bytes_read_gb, 3),
        "bandwidth_floor_step_ms": round(step_ms, 3),
        "arithmetic_intensity_flops_per_byte": round(arith_intensity, 2),
        "bottleneck": "memory_bound" if arith_intensity < 100.0 else "compute_bound",
    }


_DISPATCH = {
    "calc_active_params": _tool_calc_active_params,
    "calc_load_balance": _tool_calc_load_balance,
    "simulate_capacity_factor": _tool_simulate_capacity_factor,
    "estimate_moe_bandwidth": _tool_estimate_moe_bandwidth,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description="MoE Routing Calculator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
