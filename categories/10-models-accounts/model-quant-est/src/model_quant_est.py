"""Pure-stdlib analytical LLM VRAM, GQA KV-cache, and throughput calculator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-model-quant-est"

# Effective bits per parameter (including typical scale/zero-point/block overhead).
_QUANT_BITS: dict[str, float] = {
    "FP32": 32.0,
    "FP16": 16.0,
    "BF16": 16.0,
    "FP8": 8.0,
    "INT8": 8.25,
    "Q8_0": 8.5,
    "Q6_K": 6.6,
    "Q5_K_M": 5.7,
    "Q4_K_M": 4.85,
    "INT4": 4.3,
    "Q3_K_M": 3.9,
}

_KV_BYTES_PER_ELEM: dict[str, float] = {
    "FP16": 2.0,
    "BF16": 2.0,
    "FP8": 1.0,
    "INT8": 1.0,
    "FP32": 4.0,
}

_GPU_PROFILES: tuple[dict[str, Any], ...] = (
    {"id": "tier-16g", "label": "16 GiB Consumer", "vram_gib": 16.0, "bandwidth_gbs": 448.0},
    {"id": "tier-24g", "label": "24 GiB Workstation", "vram_gib": 24.0, "bandwidth_gbs": 1008.0},
    {"id": "tier-48g", "label": "48 GiB Pro Server", "vram_gib": 48.0, "bandwidth_gbs": 864.0},
    {"id": "tier-80g", "label": "80 GiB Datacenter", "vram_gib": 80.0, "bandwidth_gbs": 2039.0},
    {"id": "tier-141g", "label": "141 GiB High-BW", "vram_gib": 141.0, "bandwidth_gbs": 4800.0},
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_vram",
        "description": "Compute LLM weight, GQA KV-cache, runtime overhead, and total VRAM in GiB.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "params_b": {"type": "number", "description": "Total parameters in billions."},
                "quant": {"type": "string", "description": "Quantization format (e.g. FP16, INT8, Q4_K_M, INT4)."},
                "context_len": {"type": "integer"},
                "batch_size": {"type": "integer"},
                "num_layers": {"type": "integer"},
                "num_kv_heads": {"type": "integer"},
                "head_dim": {"type": "integer"},
                "kv_dtype": {"type": "string"},
                "overhead_ratio": {"type": "number"},
            },
            "required": ["params_b"],
        },
    },
    {
        "name": "gpu_fit_matrix",
        "description": "Evaluate single- and multi-GPU tensor-parallel fit across standard VRAM tiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "params_b": {"type": "number"},
                "quant": {"type": "string"},
                "context_len": {"type": "integer"},
                "batch_size": {"type": "integer"},
                "num_layers": {"type": "integer"},
                "num_kv_heads": {"type": "integer"},
                "head_dim": {"type": "integer"},
                "kv_dtype": {"type": "string"},
                "max_gpus": {"type": "integer"},
            },
            "required": ["params_b"],
        },
    },
    {
        "name": "estimate_throughput",
        "description": "Estimate theoretical memory-bandwidth-bound decode tokens/sec ceiling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "params_b": {"type": "number"},
                "quant": {"type": "string"},
                "gpu_bandwidth_gbs": {"type": "number"},
                "num_gpus": {"type": "integer"},
                "efficiency": {"type": "number"},
                "active_params_b": {"type": "number"},
            },
            "required": ["params_b", "gpu_bandwidth_gbs"],
        },
    },
    {
        "name": "compare_quant_formats",
        "description": "Compare VRAM footprint and throughput across multiple quantization formats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "params_b": {"type": "number"},
                "formats": {"type": "array", "items": {"type": "string"}},
                "context_len": {"type": "integer"},
                "batch_size": {"type": "integer"},
                "gpu_bandwidth_gbs": {"type": "number"},
            },
            "required": ["params_b"],
        },
    },
]


def _normalize_quant(quant: str) -> str:
    key = str(quant).strip().upper()
    if key not in _QUANT_BITS:
        raise ValueError(f"Unsupported quant format '{quant}'. Supported: {sorted(_QUANT_BITS.keys())}")
    return key


def _infer_arch(params_b: float) -> tuple[int, int, int]:
    """Infer reasonable default (num_layers, num_kv_heads, head_dim) for rough sizing."""
    if params_b <= 4:
        return 28, 4, 128
    if params_b <= 10:
        return 32, 8, 128
    if params_b <= 20:
        return 40, 8, 128
    if params_b <= 40:
        return 60, 8, 128
    return 80, 8, 128


def estimate_vram(
    params_b: float,
    quant: str = "FP16",
    context_len: int = 8192,
    batch_size: int = 1,
    num_layers: int | None = None,
    num_kv_heads: int | None = None,
    head_dim: int | None = None,
    kv_dtype: str = "FP16",
    overhead_ratio: float = 0.12,
) -> dict[str, Any]:
    """Calculate weight, GQA KV-cache, overhead, and total VRAM in GiB."""
    pb = float(params_b)
    if pb <= 0:
        raise ValueError("params_b must be > 0")
    if context_len < 1 or batch_size < 1:
        raise ValueError("context_len and batch_size must be >= 1")
    if not (0.0 <= overhead_ratio <= 1.0):
        raise ValueError("overhead_ratio must be in [0.0, 1.0]")

    q_key = _normalize_quant(quant)
    kv_key = str(kv_dtype).strip().upper()
    if kv_key not in _KV_BYTES_PER_ELEM:
        raise ValueError(f"Unsupported kv_dtype '{kv_dtype}'. Supported: {sorted(_KV_BYTES_PER_ELEM.keys())}")

    def_layers, def_kv_heads, def_head_dim = _infer_arch(pb)
    layers = int(num_layers) if num_layers is not None else def_layers
    kv_heads = int(num_kv_heads) if num_kv_heads is not None else def_kv_heads
    h_dim = int(head_dim) if head_dim is not None else def_head_dim
    if layers < 1 or kv_heads < 1 or h_dim < 1:
        raise ValueError("architecture dimensions must be >= 1")

    bytes_per_param = _QUANT_BITS[q_key] / 8.0
    weight_bytes = pb * 1e9 * bytes_per_param
    # K and V tensors -> factor of 2.
    kv_bytes = 2.0 * layers * kv_heads * h_dim * _KV_BYTES_PER_ELEM[kv_key] * context_len * batch_size
    gib = 1024.0 ** 3
    weight_gib = weight_bytes / gib
    kv_gib = kv_bytes / gib
    overhead_gib = (weight_gib + kv_gib) * overhead_ratio + 0.5
    total_gib = weight_gib + kv_gib + overhead_gib

    return {
        "params_b": pb,
        "quant": q_key,
        "effective_bits_per_param": _QUANT_BITS[q_key],
        "context_len": context_len,
        "batch_size": batch_size,
        "kv_dtype": kv_key,
        "architecture": {"num_layers": layers, "num_kv_heads": kv_heads, "head_dim": h_dim},
        "weight_vram_gib": round(weight_gib, 3),
        "kv_cache_vram_gib": round(kv_gib, 3),
        "overhead_vram_gib": round(overhead_gib, 3),
        "total_vram_gib": round(total_gib, 3),
    }


def gpu_fit_matrix(
    params_b: float,
    quant: str = "Q4_K_M",
    context_len: int = 8192,
    batch_size: int = 1,
    num_layers: int | None = None,
    num_kv_heads: int | None = None,
    head_dim: int | None = None,
    kv_dtype: str = "FP16",
    max_gpus: int = 8,
) -> dict[str, Any]:
    """Recommend single- and multi-GPU deployments fitting required VRAM."""
    if max_gpus < 1:
        raise ValueError("max_gpus must be >= 1")
    vram = estimate_vram(
        params_b=params_b,
        quant=quant,
        context_len=context_len,
        batch_size=batch_size,
        num_layers=num_layers,
        num_kv_heads=num_kv_heads,
        head_dim=head_dim,
        kv_dtype=kv_dtype,
    )
    needed = vram["total_vram_gib"]
    recommendations: list[dict[str, Any]] = []

    for prof in _GPU_PROFILES:
        cap = prof["vram_gib"]
        raw_count = math.ceil(needed / cap)
        # Round up to typical tensor-parallel power-of-two counts when > 2.
        tp_count = raw_count if raw_count <= 2 else (4 if raw_count <= 4 else (8 if raw_count <= 8 else raw_count))
        fits = tp_count <= max_gpus
        total_cap = tp_count * cap
        headroom = total_cap - needed
        recommendations.append({
            "gpu_tier": prof["id"],
            "label": prof["label"],
            "gpus_needed": tp_count,
            "fits_within_limit": fits,
            "total_vram_gib": total_cap,
            "headroom_gib": round(headroom, 2),
            "utilization_pct": round((needed / total_cap * 100.0) if total_cap else 0.0, 1),
        })

    return {
        "required_vram_gib": needed,
        "quant": vram["quant"],
        "recommendations": recommendations,
    }


def estimate_throughput(
    params_b: float,
    quant: str = "Q4_K_M",
    gpu_bandwidth_gbs: float = 1008.0,
    num_gpus: int = 1,
    efficiency: float = 0.65,
    active_params_b: float | None = None,
) -> dict[str, Any]:
    """Estimate memory-bandwidth-bound decode tokens/sec ceiling."""
    pb = float(params_b)
    if pb <= 0:
        raise ValueError("params_b must be > 0")
    if gpu_bandwidth_gbs <= 0 or num_gpus < 1:
        raise ValueError("gpu_bandwidth_gbs must be > 0 and num_gpus >= 1")
    if not (0.1 <= efficiency <= 1.0):
        raise ValueError("efficiency must be in [0.1, 1.0]")
    q_key = _normalize_quant(quant)
    active = float(active_params_b) if active_params_b is not None else pb
    if active <= 0 or active > pb:
        raise ValueError("active_params_b must be in (0, params_b]")

    active_gb = active * (_QUANT_BITS[q_key] / 8.0)
    total_bw = gpu_bandwidth_gbs * num_gpus
    # Account for slight TP all-reduce overhead when scaling > 1 GPU.
    tp_scale = 1.0 if num_gpus == 1 else (0.90 ** min(3, num_gpus - 1))
    effective_bw = total_bw * efficiency * tp_scale
    tps = effective_bw / active_gb if active_gb > 0 else 0.0

    return {
        "params_b": pb,
        "active_params_b": active,
        "quant": q_key,
        "active_weights_gb": round(active_gb, 3),
        "effective_bandwidth_gbs": round(effective_bw, 1),
        "est_decode_tokens_per_sec": round(tps, 2),
        "est_ms_per_token": round((1000.0 / tps) if tps > 0 else 0.0, 2),
    }


def compare_quant_formats(
    params_b: float,
    formats: list[str] | None = None,
    context_len: int = 8192,
    batch_size: int = 1,
    gpu_bandwidth_gbs: float = 1008.0,
) -> dict[str, Any]:
    """Compare VRAM and decode throughput across quantization formats."""
    targets = formats or ["FP16", "INT8", "Q6_K", "Q4_K_M", "INT4"]
    rows: list[dict[str, Any]] = []
    for fmt in targets:
        v = estimate_vram(params_b=params_b, quant=fmt, context_len=context_len, batch_size=batch_size)
        t = estimate_throughput(params_b=params_b, quant=fmt, gpu_bandwidth_gbs=gpu_bandwidth_gbs)
        rows.append({
            "quant": v["quant"],
            "weight_vram_gib": v["weight_vram_gib"],
            "kv_cache_vram_gib": v["kv_cache_vram_gib"],
            "total_vram_gib": v["total_vram_gib"],
            "est_decode_tps": t["est_decode_tokens_per_sec"],
        })
    return {"params_b": float(params_b), "context_len": context_len, "comparison": rows}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "estimate_vram":
            result = estimate_vram(**args)
        elif tool_name == "gpu_fit_matrix":
            result = gpu_fit_matrix(**args)
        elif tool_name == "estimate_throughput":
            result = estimate_throughput(**args)
        elif tool_name == "compare_quant_formats":
            result = compare_quant_formats(**args)
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="LLM VRAM & quantization estimator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
