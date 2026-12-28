"""Offline analytical KV-cache eviction policy simulator."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-kv-cache-evict"
SUPPORTED_POLICIES = ("sliding_window", "attention_sink", "heavy_hitter")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_eviction",
        "description": "Simulate a KV-cache eviction policy under a strict token budget on an attention trace.",
        "inputSchema": {
            "type": "object",
            "required": ["trace", "budget"],
            "properties": {
                "trace": {"type": "array", "items": {"type": "array"}},
                "budget": {"type": "integer"},
                "policy": {"type": "string", "default": "heavy_hitter"},
                "sink_tokens": {"type": "integer", "default": 2},
                "recent_window": {"type": "integer", "default": 4},
                "decay": {"type": "number", "default": 0.9},
            },
        },
    },
    {
        "name": "compare_policies",
        "description": "Compare sliding_window, attention_sink, and heavy_hitter policies on the same trace.",
        "inputSchema": {
            "type": "object",
            "required": ["trace", "budget"],
            "properties": {
                "trace": {"type": "array", "items": {"type": "array"}},
                "budget": {"type": "integer"},
                "sink_tokens": {"type": "integer", "default": 2},
                "recent_window": {"type": "integer", "default": 4},
                "decay": {"type": "number", "default": 0.9},
            },
        },
    },
    {
        "name": "estimate_memory_budget",
        "description": "Estimate KV-cache memory per token and maximum cacheable tokens under a memory cap.",
        "inputSchema": {
            "type": "object",
            "required": ["memory_gb", "num_layers", "num_kv_heads", "head_dim"],
            "properties": {
                "memory_gb": {"type": "number"},
                "num_layers": {"type": "integer"},
                "num_kv_heads": {"type": "integer"},
                "head_dim": {"type": "integer"},
                "dtype_bytes": {"type": "integer", "default": 2},
                "reserve_ratio": {"type": "number", "default": 0.1},
                "batch_size": {"type": "integer", "default": 1},
            },
        },
    },
    {
        "name": "generate_synthetic_trace",
        "description": "Generate a deterministic synthetic attention trace with sink tokens and heavy hitters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "seq_len": {"type": "integer", "default": 20},
                "sink_tokens": {"type": "integer", "default": 2},
                "heavy_positions": {"type": "array", "items": {"type": "integer"}},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
]


def _validate_trace(trace: Any) -> list[list[float]]:
    if not isinstance(trace, list) or not trace:
        raise ValueError("'trace' must be a non-empty list of attention weight rows.")
    rows: list[list[float]] = []
    for step_idx, raw_row in enumerate(trace):
        if not isinstance(raw_row, list) or len(raw_row) < step_idx + 1:
            raise ValueError(f"Trace row {step_idx} must contain at least {step_idx + 1} weights.")
        vals: list[float] = []
        for weight in raw_row[: step_idx + 1]:
            if isinstance(weight, bool) or not isinstance(weight, (int, float)):
                raise ValueError(f"Trace row {step_idx} contains non-numeric weight.")
            vals.append(max(0.0, float(weight)))
        total = sum(vals)
        if total > 0:
            vals = [v / total for v in vals]
        rows.append(vals)
    return rows


def _select_eviction_victim(
    policy: str,
    cache: list[int],
    scores: dict[int, float],
    sink_tokens: int,
    recent_window: int,
    current_step: int,
) -> int:
    if policy == "sliding_window":
        return min(cache)

    sinks = {pos for pos in cache if pos < sink_tokens}
    if policy == "attention_sink":
        candidates = [pos for pos in cache if pos not in sinks]
        return min(candidates) if candidates else min(cache)

    recent_cutoff = current_step - max(0, recent_window) + 1
    protected = sinks | {pos for pos in cache if pos >= recent_cutoff}
    candidates = [pos for pos in cache if pos not in protected]
    if not candidates:
        candidates = [pos for pos in cache if pos not in sinks] or list(cache)
    return min(candidates, key=lambda pos: (scores.get(pos, 0.0), pos))


def _simulate_single(
    rows: list[list[float]],
    budget: int,
    policy: str,
    sink_tokens: int,
    recent_window: int,
    decay: float,
) -> dict[str, Any]:
    if policy not in SUPPORTED_POLICIES:
        raise ValueError(f"Unsupported policy '{policy}'. Use one of: {', '.join(SUPPORTED_POLICIES)}.")
    if budget < 1:
        raise ValueError("'budget' must be >= 1.")
    if not 0.0 < decay <= 1.0:
        raise ValueError("'decay' must be within (0, 1].")

    effective_sink = max(0, min(sink_tokens, budget - 1 if budget > 1 else 0))
    effective_recent = max(0, min(recent_window, max(0, budget - effective_sink)))
    cache: list[int] = []
    scores: dict[int, float] = {}
    eviction_count = 0
    retained_mass_sum = 0.0
    total_mass_sum = 0.0
    sink_hits = 0
    sink_possible = 0
    evicted_positions: list[int] = []
    per_step: list[dict[str, Any]] = []

    for step, weights in enumerate(rows):
        cache.append(step)
        for pos in cache:
            scores[pos] = scores.get(pos, 0.0) * decay + weights[pos]

        total_mass = sum(weights)
        if len(cache) > budget:
            victim = _select_eviction_victim(
                policy, cache, scores, effective_sink, effective_recent, step
            )
            cache.remove(victim)
            evicted_positions.append(victim)
            eviction_count += 1

        kept_mass = sum(weights[pos] for pos in cache)
        retained_mass_sum += kept_mass
        total_mass_sum += total_mass
        step_sinks = min(effective_sink, step + 1)
        sink_possible += step_sinks
        sink_hits += sum(1 for pos in cache if pos < effective_sink)

        if step < 4 or step == len(rows) - 1 or len(cache) == budget:
            per_step.append(
                {
                    "step": step,
                    "kept_count": len(cache),
                    "retained_attention_mass": round(kept_mass, 4),
                    "dropped_attention_mass": round(max(0.0, total_mass - kept_mass), 4),
                }
            )

    global_scores: dict[int, float] = {}
    for weights in rows:
        for pos, val in enumerate(weights):
            global_scores[pos] = global_scores.get(pos, 0.0) + val
    top_k = max(1, min(budget, len(rows)))
    oracle_heavy = {
        pos for pos, _ in sorted(global_scores.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
    }
    final_cache = sorted(cache)
    heavy_recall = len(oracle_heavy & set(final_cache)) / len(oracle_heavy)
    attn_recall = (retained_mass_sum / total_mass_sum) if total_mass_sum > 0 else 1.0
    sink_retention = (sink_hits / sink_possible) if sink_possible > 0 else 1.0

    composite = round(0.55 * attn_recall + 0.25 * heavy_recall + 0.20 * sink_retention, 4)
    return {
        "policy": policy,
        "seq_len": len(rows),
        "budget": budget,
        "sink_tokens": effective_sink,
        "recent_window": effective_recent,
        "eviction_count": eviction_count,
        "eviction_rate": round(eviction_count / len(rows), 4),
        "attention_mass_recall": round(attn_recall, 4),
        "attention_mass_loss": round(max(0.0, 1.0 - attn_recall), 4),
        "sink_retention_rate": round(sink_retention, 4),
        "heavy_hitter_recall": round(heavy_recall, 4),
        "composite_score": composite,
        "final_cache_positions": final_cache,
        "evicted_sample": evicted_positions[:12],
        "step_samples": per_step[-6:],
    }


def _tool_simulate_eviction(args: dict[str, Any]) -> dict[str, Any]:
    rows = _validate_trace(args.get("trace"))
    return _simulate_single(
        rows=rows,
        budget=int(args["budget"]),
        policy=str(args.get("policy", "heavy_hitter")).strip().lower(),
        sink_tokens=int(args.get("sink_tokens", 2)),
        recent_window=int(args.get("recent_window", 4)),
        decay=float(args.get("decay", 0.9)),
    )


def _tool_compare_policies(args: dict[str, Any]) -> dict[str, Any]:
    rows = _validate_trace(args.get("trace"))
    budget = int(args["budget"])
    sink_tokens = int(args.get("sink_tokens", 2))
    recent_window = int(args.get("recent_window", 4))
    decay = float(args.get("decay", 0.9))

    results = [
        _simulate_single(rows, budget, pol, sink_tokens, recent_window, decay)
        for pol in SUPPORTED_POLICIES
    ]
    ranked = sorted(results, key=lambda r: (-r["composite_score"], -r["attention_mass_recall"]))
    best = ranked[0]
    baseline = next(r for r in results if r["policy"] == "sliding_window")
    return {
        "seq_len": len(rows),
        "budget": budget,
        "best_policy": best["policy"],
        "gain_over_sliding_window": round(
            best["attention_mass_recall"] - baseline["attention_mass_recall"], 4
        ),
        "ranking": [r["policy"] for r in ranked],
        "policies": results,
    }


def _tool_estimate_memory_budget(args: dict[str, Any]) -> dict[str, Any]:
    memory_gb = float(args["memory_gb"])
    num_layers = int(args["num_layers"])
    num_kv_heads = int(args["num_kv_heads"])
    head_dim = int(args["head_dim"])
    dtype_bytes = int(args.get("dtype_bytes", 2))
    reserve_ratio = float(args.get("reserve_ratio", 0.1))
    batch_size = int(args.get("batch_size", 1))

    if memory_gb <= 0 or num_layers <= 0 or num_kv_heads <= 0 or head_dim <= 0:
        raise ValueError("memory_gb, num_layers, num_kv_heads, and head_dim must be positive.")
    if dtype_bytes not in (1, 2, 4):
        raise ValueError("dtype_bytes must be one of 1, 2, or 4.")
    if not 0.0 <= reserve_ratio < 1.0:
        raise ValueError("reserve_ratio must be within [0, 1).")
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1.")

    bytes_per_token = 2 * num_layers * num_kv_heads * head_dim * dtype_bytes * batch_size
    usable_bytes = memory_gb * (1024**3) * (1.0 - reserve_ratio)
    max_tokens = int(usable_bytes // bytes_per_token)
    return {
        "bytes_per_token": bytes_per_token,
        "kb_per_token": round(bytes_per_token / 1024.0, 2),
        "usable_memory_gb": round(usable_bytes / (1024**3), 4),
        "max_tokens": max_tokens,
        "suggested_sink_tokens": min(4, max(0, max_tokens // 16)),
        "suggested_recent_window": min(512, max(16, max_tokens // 4)) if max_tokens >= 64 else max_tokens,
    }


def _tool_generate_synthetic_trace(args: dict[str, Any]) -> dict[str, Any]:
    seq_len = int(args.get("seq_len", 20))
    sink_tokens = max(0, int(args.get("sink_tokens", 2)))
    seed = int(args.get("seed", 42))
    if seq_len < 2 or seq_len > 256:
        raise ValueError("seq_len must be within [2, 256].")
    heavy_raw = args.get("heavy_positions")
    if heavy_raw is None:
        heavy_set = {pos for pos in (seq_len // 4, seq_len // 2) if pos >= sink_tokens}
    else:
        heavy_set = {int(p) for p in heavy_raw if 0 <= int(p) < seq_len}

    rng = random.Random(seed)
    trace: list[list[float]] = []
    for step in range(seq_len):
        raw: list[float] = []
        for pos in range(step + 1):
            dist = step - pos
            recency = math.exp(-0.22 * dist)
            val = 0.05 + 0.65 * recency + rng.uniform(0.0, 0.04)
            if pos < sink_tokens:
                val += 1.6 / max(1, sink_tokens)
            if pos in heavy_set:
                val += 0.9
            raw.append(val)
        total = sum(raw)
        trace.append([round(v / total, 5) for v in raw])

    return {
        "seq_len": seq_len,
        "sink_tokens": sink_tokens,
        "heavy_positions": sorted(heavy_set),
        "seed": seed,
        "trace": trace,
    }


_DISPATCH = {
    "simulate_eviction": _tool_simulate_eviction,
    "compare_policies": _tool_compare_policies,
    "estimate_memory_budget": _tool_estimate_memory_budget,
    "generate_synthetic_trace": _tool_generate_synthetic_trace,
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
    parser = argparse.ArgumentParser(description="KV-Cache Eviction Simulator CLI")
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
