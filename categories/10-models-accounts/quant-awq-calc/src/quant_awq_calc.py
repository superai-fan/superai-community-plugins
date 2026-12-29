"""Offline analytical weight and KV quantization error simulator."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-quant-awq-calc"

# Canonical 16-level NormalFloat (NF4) codebook in [-1, 1]
_NF4_LEVELS = (
    -1.0,
    -0.6962,
    -0.5251,
    -0.3949,
    -0.2844,
    -0.1848,
    -0.0911,
    0.0,
    0.0796,
    0.1609,
    0.2461,
    0.3379,
    0.4407,
    0.5626,
    0.7230,
    1.0,
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "quantize_rtn",
        "description": "Measure symmetric or asymmetric round-to-nearest quantization error.",
        "inputSchema": {
            "type": "object",
            "required": ["values"],
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "bits": {"type": "integer", "default": 4},
                "symmetric": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "quantize_group_int4",
        "description": "Measure group-wise INT4 quantization error with scale overhead and optional AWQ-lite scaling.",
        "inputSchema": {
            "type": "object",
            "required": ["values"],
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "group_size": {"type": "integer", "default": 64},
                "salient_scale": {"type": "number", "default": 1.0},
                "salient_top_k": {"type": "integer", "default": 0},
            },
        },
    },
    {
        "name": "quantize_nf4_lite",
        "description": "Measure 4-bit NormalFloat codebook quantization error with block absmax scaling.",
        "inputSchema": {
            "type": "object",
            "required": ["values"],
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "block_size": {"type": "integer", "default": 64},
            },
        },
    },
    {
        "name": "compare_quant_methods",
        "description": "Compare RTN-INT4, group INT4, AWQ-lite INT4, NF4-lite, and FP8-E4M3-lite on a tensor.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array", "items": {"type": "number"}},
                "distribution": {"type": "string", "default": "gaussian"},
                "length": {"type": "integer", "default": 256},
                "group_size": {"type": "integer", "default": 64},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]


def _validate_values(values: Any) -> list[float]:
    if not isinstance(values, list) or not values:
        raise ValueError("'values' must be a non-empty array of numbers.")
    out: list[float] = []
    for val in values:
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
            raise ValueError("All values must be finite numbers.")
        out.append(float(val))
    return out


def _generate_synthetic(distribution: str, length: int, seed: int) -> list[float]:
    if length < 8 or length > 4096:
        raise ValueError("'length' must be within [8, 4096].")
    dist = distribution.strip().lower()
    if dist not in ("gaussian", "laplace", "outlier"):
        raise ValueError("'distribution' must be 'gaussian', 'laplace', or 'outlier'.")
    rng = random.Random(seed)
    vals: list[float] = []
    for _ in range(length):
        if dist == "gaussian":
            vals.append(rng.gauss(0.0, 0.05))
        elif dist == "laplace":
            u = rng.uniform(-0.4999, 0.4999)
            vals.append(-0.04 * math.copysign(1.0, u) * math.log(1.0 - 2.0 * abs(u)))
        else:
            vals.append(rng.gauss(0.0, 0.04) * (10.0 if rng.random() < 0.04 else 1.0))
    return vals


def _error_metrics(orig: list[float], recon: list[float], eff_bits: float) -> dict[str, Any]:
    n = len(orig)
    sq_err = sum((a - b) ** 2 for a, b in zip(orig, recon))
    mse = sq_err / n
    rmse = math.sqrt(mse)
    max_abs = max(abs(a - b) for a, b in zip(orig, recon))
    sig_pow = sum(a * a for a in orig) / n
    if mse <= 1e-18:
        sqnr_db = 120.0
    elif sig_pow <= 1e-18:
        sqnr_db = 0.0
    else:
        sqnr_db = 10.0 * math.log10(sig_pow / mse)
    dot = sum(a * b for a, b in zip(orig, recon))
    n1 = math.sqrt(sum(a * a for a in orig))
    n2 = math.sqrt(sum(b * b for b in recon))
    cosine = (dot / (n1 * n2)) if (n1 > 0 and n2 > 0) else 1.0
    return {
        "count": n,
        "effective_bits_per_weight": round(eff_bits, 3),
        "compression_vs_fp16": round(16.0 / eff_bits, 3) if eff_bits > 0 else 1.0,
        "mse": round(mse, 8),
        "rmse": round(rmse, 6),
        "max_abs_error": round(max_abs, 6),
        "sqnr_db": round(sqnr_db, 3),
        "cosine_similarity": round(cosine, 6),
    }


def _rtn_block(block: list[float], bits: int, symmetric: bool) -> list[float]:
    if not block:
        return []
    if symmetric:
        qmax = (1 << (bits - 1)) - 1
        amax = max(abs(v) for v in block)
        if amax == 0.0:
            return [0.0] * len(block)
        scale = amax / qmax
        return [max(-qmax, min(qmax, round(v / scale))) * scale for v in block]
    qmax = (1 << bits) - 1
    vmin, vmax = min(block), max(block)
    if vmax == vmin:
        return list(block)
    scale = (vmax - vmin) / qmax
    zero_pt = round(-vmin / scale)
    return [(max(0, min(qmax, round(v / scale + zero_pt))) - zero_pt) * scale for v in block]


def _group_int4_core(
    values: list[float],
    group_size: int,
    salient_scale: float,
    salient_top_k: int,
) -> dict[str, Any]:
    if group_size < 4:
        raise ValueError("'group_size' must be >= 4.")
    if salient_scale <= 0:
        raise ValueError("'salient_scale' must be > 0.")

    scaled = list(values)
    protected_idx: set[int] = set()
    if salient_top_k > 0 and salient_scale != 1.0:
        top_idx = sorted(range(len(values)), key=lambda i: abs(values[i]), reverse=True)[:salient_top_k]
        protected_idx = set(top_idx)
        for idx in protected_idx:
            scaled[idx] = values[idx] * salient_scale

    recon: list[float] = []
    for start in range(0, len(scaled), group_size):
        chunk = scaled[start : start + group_size]
        recon.extend(_rtn_block(chunk, bits=4, symmetric=False))

    for idx in protected_idx:
        recon[idx] /= salient_scale

    # 4 bits/weight + 16-bit scale + 4-bit zero-point per group
    eff_bits = 4.0 + (20.0 / group_size)
    metrics = _error_metrics(values, recon, eff_bits)
    return {
        "method": "awq_lite_int4" if protected_idx else "group_int4",
        "group_size": group_size,
        "salient_channels_scaled": len(protected_idx),
        **metrics,
    }


def _nf4_core(values: list[float], block_size: int) -> dict[str, Any]:
    if block_size < 4:
        raise ValueError("'block_size' must be >= 4.")
    recon: list[float] = []
    for start in range(0, len(values), block_size):
        chunk = values[start : start + block_size]
        amax = max(abs(v) for v in chunk)
        if amax == 0.0:
            recon.extend([0.0] * len(chunk))
            continue
        for v in chunk:
            norm = max(-1.0, min(1.0, v / amax))
            nearest = min(_NF4_LEVELS, key=lambda lvl: abs(lvl - norm))
            recon.append(nearest * amax)
    eff_bits = 4.0 + (16.0 / block_size)
    return {"method": "nf4_lite", "block_size": block_size, **_error_metrics(values, recon, eff_bits)}


def _fp8_e4m3_lite_core(values: list[float]) -> dict[str, Any]:
    # 4 exponent bits (bias=7), 3 mantissa bits (8 steps per octave), max 448.0
    recon: list[float] = []
    max_fp8 = 448.0
    for v in values:
        if v == 0.0:
            recon.append(0.0)
            continue
        sign = -1.0 if v < 0 else 1.0
        av = min(max_fp8, abs(v))
        exp = math.floor(math.log2(av))
        exp = max(-6, min(8, exp))
        step = 2.0 ** (exp - 3)
        quant = round(av / step) * step
        recon.append(sign * min(max_fp8, quant))
    return {"method": "fp8_e4m3_lite", **_error_metrics(values, recon, 8.0)}


def _tool_quantize_rtn(args: dict[str, Any]) -> dict[str, Any]:
    vals = _validate_values(args.get("values"))
    bits = int(args.get("bits", 4))
    if bits < 2 or bits > 16:
        raise ValueError("'bits' must be within [2, 16].")
    symmetric = bool(args.get("symmetric", True))
    recon = _rtn_block(vals, bits=bits, symmetric=symmetric)
    return {"method": f"rtn_int{bits}", "symmetric": symmetric, **_error_metrics(vals, recon, float(bits))}


def _tool_quantize_group_int4(args: dict[str, Any]) -> dict[str, Any]:
    vals = _validate_values(args.get("values"))
    return _group_int4_core(
        vals,
        group_size=int(args.get("group_size", 64)),
        salient_scale=float(args.get("salient_scale", 1.0)),
        salient_top_k=max(0, int(args.get("salient_top_k", 0))),
    )


def _tool_quantize_nf4_lite(args: dict[str, Any]) -> dict[str, Any]:
    vals = _validate_values(args.get("values"))
    return _nf4_core(vals, block_size=int(args.get("block_size", 64)))


def _tool_compare_quant_methods(args: dict[str, Any]) -> dict[str, Any]:
    raw_vals = args.get("values")
    if raw_vals is not None:
        vals = _validate_values(raw_vals)
        source = "custom"
    else:
        dist = str(args.get("distribution", "gaussian"))
        vals = _generate_synthetic(dist, int(args.get("length", 256)), int(args.get("seed", 42)))
        source = f"synthetic_{dist}"

    group_size = int(args.get("group_size", 64))
    top_k = max(1, len(vals) // 64)
    results = [
        {"method": "rtn_int4", **_error_metrics(vals, _rtn_block(vals, 4, True), 4.0)},
        _group_int4_core(vals, group_size=group_size, salient_scale=1.0, salient_top_k=0),
        _group_int4_core(vals, group_size=group_size, salient_scale=2.0, salient_top_k=top_k),
        _nf4_core(vals, block_size=group_size),
        _fp8_e4m3_lite_core(vals),
    ]
    best_q = max(results, key=lambda r: r["sqnr_db"])
    best_4bit = max((r for r in results if r["effective_bits_per_weight"] < 6.0), key=lambda r: r["sqnr_db"])
    return {
        "source": source,
        "tensor_length": len(vals),
        "best_quality_method": best_q["method"],
        "best_sqnr_db": best_q["sqnr_db"],
        "best_4bit_method": best_4bit["method"],
        "best_4bit_sqnr_db": best_4bit["sqnr_db"],
        "methods": results,
    }


_DISPATCH = {
    "quantize_rtn": _tool_quantize_rtn,
    "quantize_group_int4": _tool_quantize_group_int4,
    "quantize_nf4_lite": _tool_quantize_nf4_lite,
    "compare_quant_methods": _tool_compare_quant_methods,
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
    parser = argparse.ArgumentParser(description="Quantization Error Simulator CLI")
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
