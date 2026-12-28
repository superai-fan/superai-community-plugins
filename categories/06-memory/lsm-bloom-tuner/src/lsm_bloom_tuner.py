"""Analytical LSM-tree Bloom-filter, block-cache, and compaction-ratio optimizer."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-lsm-bloom-tuner"

_LN2_SQ = math.log(2.0) ** 2

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "optimize_monkey_bits",
        "description": "Compute Monkey optimal non-uniform per-level Bloom bits vs uniform allocation.",
        "parameters": {
            "type": "object",
            "properties": {
                "num_levels": {"type": "integer", "default": 4},
                "size_ratio": {"type": "integer", "default": 10},
                "avg_bits_per_key": {"type": "number", "default": 10.0},
            },
        },
    },
    {
        "name": "pareto_sweep",
        "description": "Sweep size ratios and Bloom bits-per-key and return the non-dominated Pareto frontier.",
        "parameters": {
            "type": "object",
            "properties": {
                "num_keys": {"type": "integer", "default": 1000000},
                "entry_bytes": {"type": "integer", "default": 256},
                "memtable_mb": {"type": "number", "default": 64.0},
                "size_ratios": {"type": "array", "default": [4, 6, 8, 10, 12, 16]},
                "bloom_bits": {"type": "array", "default": [4, 6, 8, 10, 12, 16]},
                "strategy": {"type": "string", "default": "leveled"},
            },
        },
    },
    {
        "name": "size_block_cache",
        "description": "Partition RAM budget across Bloom filters, index blocks, and hot data block cache.",
        "parameters": {
            "type": "object",
            "properties": {
                "total_ram_mb": {"type": "number"},
                "num_keys": {"type": "integer"},
                "entry_bytes": {"type": "integer", "default": 256},
                "bloom_bits_per_key": {"type": "number", "default": 10.0},
                "index_bytes_per_key": {"type": "number", "default": 2.0},
                "hot_fraction": {"type": "number", "default": 0.15},
            },
            "required": ["total_ram_mb", "num_keys"],
        },
    },
    {
        "name": "compare_strategies",
        "description": "Compare analytical WA, RA, and SA of leveled, tiered, and hybrid LSM strategies.",
        "parameters": {
            "type": "object",
            "properties": {
                "num_keys": {"type": "integer", "default": 1000000},
                "entry_bytes": {"type": "integer", "default": 256},
                "memtable_mb": {"type": "number", "default": 64.0},
                "size_ratio": {"type": "integer", "default": 10},
                "bloom_bits_per_key": {"type": "number", "default": 10.0},
            },
        },
    },
    {
        "name": "recommend_lsm_config",
        "description": "Select the best LSM compaction and Bloom config satisfying target amplification ceilings.",
        "parameters": {
            "type": "object",
            "properties": {
                "num_keys": {"type": "integer", "default": 1000000},
                "max_read_amp": {"type": "number", "default": 2.0},
                "max_write_amp": {"type": "number", "default": 35.0},
                "max_space_amp": {"type": "number", "default": 1.5},
                "memory_bits_per_key": {"type": "number", "default": 10.0},
            },
        },
    },
]


def _fpr_from_bits(bits: float) -> float:
    if bits <= 0.0:
        return 1.0
    return min(1.0, math.exp(-bits * _LN2_SQ))


def _level_count(num_keys: int, entry_bytes: int, memtable_mb: float, ratio: int) -> int:
    data_bytes = max(1, num_keys * entry_bytes)
    mem_bytes = max(1.0, memtable_mb * 1024 * 1024)
    if data_bytes <= mem_bytes:
        return 1
    return max(1, math.ceil(math.log(data_bytes / mem_bytes, float(ratio))))


def _monkey_alloc(num_levels: int, size_ratio: int, avg_bits: float) -> dict[str, Any]:
    if num_levels < 1 or size_ratio < 2 or avg_bits <= 0.0:
        raise ValueError("require num_levels >= 1, size_ratio >= 2, avg_bits_per_key > 0")
    # Relative level sizes: r_i = T^i / sum(T^j) for i=0..L-1.
    raw_sizes = [float(size_ratio ** i) for i in range(num_levels)]
    total_sz = sum(raw_sizes)
    fracs = [s / total_sz for s in raw_sizes]

    uniform_fprs = [_fpr_from_bits(avg_bits) for _ in range(num_levels)]
    uniform_ra = sum(uniform_fprs)

    # Optimal Monkey allocation: equal marginal gain implies p_i = T^(i - L + 1) * p_last
    # Equivalently b_i = b_last + ((L - 1 - i) * ln(T)) / (ln 2)^2, then solve for b_last
    # respecting sum(frac_i * max(0, b_i)) == avg_bits via bisection.
    step_bits = math.log(float(size_ratio)) / _LN2_SQ

    def used_budget(b_last: float) -> float:
        return sum(fracs[i] * max(0.0, b_last + (num_levels - 1 - i) * step_bits) for i in range(num_levels))

    lo, hi = -step_bits * num_levels, avg_bits + 2.0
    for _ in range(60):
        mid = (lo + hi) * 0.5
        if used_budget(mid) < avg_bits:
            lo = mid
        else:
            hi = mid
    b_last = (lo + hi) * 0.5
    monkey_bits = [round(max(0.0, b_last + (num_levels - 1 - i) * step_bits), 4) for i in range(num_levels)]
    monkey_fprs = [_fpr_from_bits(b) for b in monkey_bits]
    monkey_ra = sum(monkey_fprs)
    improvement = ((uniform_ra - monkey_ra) / max(1e-9, uniform_ra)) * 100.0
    return {
        "num_levels": num_levels,
        "size_ratio": size_ratio,
        "avg_bits_per_key": avg_bits,
        "uniform": {
            "bits_per_level": [round(avg_bits, 4)] * num_levels,
            "fpr_per_level": [round(f, 6) for f in uniform_fprs],
            "expected_zero_lookup_io": round(uniform_ra, 6),
        },
        "monkey": {
            "bits_per_level": monkey_bits,
            "fpr_per_level": [round(f, 6) for f in monkey_fprs],
            "expected_zero_lookup_io": round(monkey_ra, 6),
        },
        "improvement_pct": round(max(0.0, improvement), 2),
    }


def _analytical_metrics(num_keys: int, entry_bytes: int, mem_mb: float, ratio: int, bits: float, strategy: str) -> dict[str, float]:
    lvls = _level_count(num_keys, entry_bytes, mem_mb, ratio)
    fpr = _fpr_from_bits(bits)
    if strategy == "leveled":
        wa = float(lvls * ratio) * 0.55
        ra = 1.0 + lvls * fpr
        sa = 1.0 + 1.0 / float(ratio)
    elif strategy == "tiered":
        wa = float(lvls) * 1.1
        ra = 1.0 + lvls * (ratio * 0.5) * fpr
        sa = float(ratio) * 0.5 + 1.0
    elif strategy == "hybrid":
        wa = float(lvls) * (1.0 + 0.35 * ratio)
        ra = 1.0 + max(1, lvls - 1) * fpr + (ratio * 0.25) * fpr
        sa = 1.0 + 2.0 / float(ratio)
    else:
        raise ValueError("strategy must be 'leveled', 'tiered', or 'hybrid'")
    return {
        "levels": float(lvls),
        "write_amp": round(wa, 4),
        "read_amp": round(ra, 4),
        "space_amp": round(sa, 4),
    }


def _tool_optimize_monkey_bits(args: dict[str, Any]) -> dict[str, Any]:
    return _monkey_alloc(
        num_levels=int(args.get("num_levels", 4)),
        size_ratio=int(args.get("size_ratio", 10)),
        avg_bits=float(args.get("avg_bits_per_key", 10.0)),
    )


def _tool_pareto_sweep(args: dict[str, Any]) -> dict[str, Any]:
    n = int(args.get("num_keys", 1_000_000))
    eb = int(args.get("entry_bytes", 256))
    mem = float(args.get("memtable_mb", 64.0))
    ratios = [int(r) for r in args.get("size_ratios", [4, 6, 8, 10, 12, 16])]
    bits_list = [float(b) for b in args.get("bloom_bits", [4, 6, 8, 10, 12, 16])]
    strategy = str(args.get("strategy", "leveled"))

    points: list[dict[str, Any]] = []
    for r in ratios:
        for b in bits_list:
            m = _analytical_metrics(n, eb, mem, r, b, strategy)
            points.append({
                "size_ratio": r,
                "bloom_bits": b,
                "read_amp": m["read_amp"],
                "write_amp": m["write_amp"],
                "space_amp": m["space_amp"],
                "filter_mem_mb": round((n * b) / (8.0 * 1024 * 1024), 3),
            })

    pareto: list[dict[str, Any]] = []
    for cand in points:
        dominated = any(
            other is not cand
            and other["read_amp"] <= cand["read_amp"]
            and other["write_amp"] <= cand["write_amp"]
            and other["filter_mem_mb"] <= cand["filter_mem_mb"]
            and (
                other["read_amp"] < cand["read_amp"]
                or other["write_amp"] < cand["write_amp"]
                or other["filter_mem_mb"] < cand["filter_mem_mb"]
            )
            for other in points
        )
        if not dominated:
            pareto.append(cand)
    pareto.sort(key=lambda p: (p["read_amp"], p["write_amp"], p["filter_mem_mb"]))
    return {"strategy": strategy, "total_evaluated": len(points), "pareto_count": len(pareto), "pareto_frontier": pareto}


def _tool_size_block_cache(args: dict[str, Any]) -> dict[str, Any]:
    ram_mb = float(args["total_ram_mb"])
    num_keys = int(args["num_keys"])
    if ram_mb <= 0 or num_keys <= 0:
        raise ValueError("total_ram_mb and num_keys must be positive")
    entry_b = int(args.get("entry_bytes", 256))
    bloom_b = float(args.get("bloom_bits_per_key", 10.0))
    index_b = float(args.get("index_bytes_per_key", 2.0))
    hot_frac = max(0.01, min(1.0, float(args.get("hot_fraction", 0.15))))

    filter_mb = (num_keys * bloom_b) / (8.0 * 1024 * 1024)
    index_mb = (num_keys * index_b) / (1024 * 1024)
    overhead_mb = filter_mb + index_mb
    data_cache_mb = max(0.0, ram_mb - overhead_mb)
    hot_data_mb = (num_keys * entry_b * hot_frac) / (1024 * 1024)
    hit_est = round(min(0.99, data_cache_mb / max(1e-6, hot_data_mb)), 4)
    return {
        "total_ram_mb": round(ram_mb, 3),
        "filter_pinned_mb": round(filter_mb, 3),
        "index_pinned_mb": round(index_mb, 3),
        "data_cache_mb": round(data_cache_mb, 3),
        "hot_working_set_mb": round(hot_data_mb, 3),
        "fits_metadata_in_ram": overhead_mb <= ram_mb,
        "estimated_hot_hit_rate": hit_est,
    }


def _tool_compare_strategies(args: dict[str, Any]) -> dict[str, Any]:
    n = int(args.get("num_keys", 1_000_000))
    eb = int(args.get("entry_bytes", 256))
    mem = float(args.get("memtable_mb", 64.0))
    ratio = int(args.get("size_ratio", 10))
    bits = float(args.get("bloom_bits_per_key", 10.0))
    rows = []
    for strat in ("leveled", "tiered", "hybrid"):
        m = _analytical_metrics(n, eb, mem, ratio, bits, strat)
        rows.append({"strategy": strat, **m})
    return {"size_ratio": ratio, "bloom_bits_per_key": bits, "strategies": rows}


def _tool_recommend_lsm_config(args: dict[str, Any]) -> dict[str, Any]:
    n = int(args.get("num_keys", 1_000_000))
    max_ra = float(args.get("max_read_amp", 2.0))
    max_wa = float(args.get("max_write_amp", 35.0))
    max_sa = float(args.get("max_space_amp", 1.5))
    mem_bits = float(args.get("memory_bits_per_key", 10.0))

    feasible = []
    for strat in ("leveled", "hybrid", "tiered"):
        for ratio in (4, 6, 8, 10, 12, 16):
            m = _analytical_metrics(n, 256, 64.0, ratio, mem_bits, strat)
            if m["read_amp"] <= max_ra and m["write_amp"] <= max_wa and m["space_amp"] <= max_sa:
                cost = round(m["read_amp"] * 2.0 + m["write_amp"] * 0.1 + m["space_amp"], 4)
                feasible.append({"strategy": strat, "size_ratio": ratio, "bloom_bits_per_key": mem_bits, "score": cost, **m})
    feasible.sort(key=lambda x: x["score"])
    if not feasible:
        return {"feasible": False, "recommendation": None, "note": "Relax amplification ceilings or raise memory_bits_per_key."}
    return {"feasible": True, "recommendation": feasible[0], "alternatives": feasible[1:4]}


_HANDLERS = {
    "optimize_monkey_bits": _tool_optimize_monkey_bits,
    "pareto_sweep": _tool_pareto_sweep,
    "size_block_cache": _tool_size_block_cache,
    "compare_strategies": _tool_compare_strategies,
    "recommend_lsm_config": _tool_recommend_lsm_config,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments if arguments is not None else {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LSM Bloom & Cache Tuner CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    if not isinstance(parsed_args, dict):
        print(json.dumps({"ok": False, "error": "Arguments JSON must be an object"}))
        return 2
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
