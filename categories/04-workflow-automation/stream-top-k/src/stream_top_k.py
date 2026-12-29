"""Pure-stdlib streaming Heavy-Hitters (Space-Saving & Misra-Gries) analyzer."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-stream-top-k"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "space_saving_topk",
        "description": "Compute approximate top-K heavy hitters with Space-Saving error bounds.",
        "input_schema": {
            "type": "object",
            "required": ["items", "capacity"],
            "properties": {
                "items": {"type": "array"},
                "capacity": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
        },
    },
    {
        "name": "misra_gries_topk",
        "description": "Compute frequent items using Misra-Gries bounded-memory counters.",
        "input_schema": {
            "type": "object",
            "required": ["items", "capacity"],
            "properties": {
                "items": {"type": "array"},
                "capacity": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
        },
    },
    {
        "name": "compare_exact_vs_sketch",
        "description": "Benchmark Space-Saving and Misra-Gries recall and error against exact counts.",
        "input_schema": {
            "type": "object",
            "required": ["items", "capacity"],
            "properties": {
                "items": {"type": "array"},
                "capacity": {"type": "integer"},
                "top_k": {"type": "integer"},
            },
        },
    },
    {
        "name": "detect_burst_keys",
        "description": "Identify keys surging between baseline and current streaming windows.",
        "input_schema": {
            "type": "object",
            "required": ["baseline_items", "current_items"],
            "properties": {
                "baseline_items": {"type": "array"},
                "current_items": {"type": "array"},
                "min_ratio": {"type": "number"},
                "min_current_count": {"type": "integer"},
            },
        },
    },
    {
        "name": "size_sketch_counters",
        "description": "Calculate counter count and memory bytes for a target relative error epsilon.",
        "input_schema": {
            "type": "object",
            "required": ["epsilon"],
            "properties": {
                "epsilon": {"type": "number"},
                "bytes_per_counter": {"type": "integer"},
            },
        },
    },
]


def _norm_items(raw: Any) -> list[str]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("items must be a non-empty list")
    return [str(x) for x in raw]


def space_saving_topk(args: dict[str, Any]) -> dict[str, Any]:
    """Run Space-Saving streaming heavy-hitters sketch with error bounds."""
    items = _norm_items(args.get("items"))
    capacity = int(args.get("capacity", 0))
    if capacity < 1:
        raise ValueError("capacity must be >= 1")
    top_k = max(1, int(args.get("top_k", capacity)))

    counts: dict[str, int] = {}
    errors: dict[str, int] = {}
    for key in items:
        if key in counts:
            counts[key] += 1
        elif len(counts) < capacity:
            counts[key] = 1
            errors[key] = 0
        else:
            min_key = min(counts, key=lambda k: counts[k])
            min_val = counts.pop(min_key)
            errors.pop(min_key, None)
            counts[key] = min_val + 1
            errors[key] = min_val

    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
    n = len(items)
    return {
        "algorithm": "space_saving",
        "total_items": n,
        "capacity": capacity,
        "max_error_bound": n // capacity,
        "top_items": [
            {
                "key": k,
                "est_count": c,
                "error_bound": errors[k],
                "min_true_count": max(0, c - errors[k]),
                "est_share": round(c / n, 4),
            }
            for k, c in ordered
        ],
    }


def misra_gries_topk(args: dict[str, Any]) -> dict[str, Any]:
    """Run Misra-Gries frequent-items sketch with deterministic frequency guarantee."""
    items = _norm_items(args.get("items"))
    capacity = int(args.get("capacity", 0))
    if capacity < 1:
        raise ValueError("capacity must be >= 1")
    top_k = max(1, int(args.get("top_k", capacity)))

    counters: dict[str, int] = {}
    for key in items:
        if key in counters:
            counters[key] += 1
        elif len(counters) < capacity:
            counters[key] = 1
        else:
            to_drop: list[str] = []
            for ck in list(counters.keys()):
                counters[ck] -= 1
                if counters[ck] <= 0:
                    to_drop.append(ck)
            for ck in to_drop:
                del counters[ck]

    ordered = sorted(counters.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
    n = len(items)
    error_bound = n // (capacity + 1)
    return {
        "algorithm": "misra_gries",
        "total_items": n,
        "capacity": capacity,
        "max_error_bound": error_bound,
        "guarantee_threshold": round(n / (capacity + 1), 2),
        "top_items": [
            {"key": k, "lower_count": c, "upper_count": c + error_bound, "est_share": round(c / n, 4)}
            for k, c in ordered
        ],
    }


def compare_exact_vs_sketch(args: dict[str, Any]) -> dict[str, Any]:
    """Compare Space-Saving and Misra-Gries top-K recall and error against exact Counter."""
    items = _norm_items(args.get("items"))
    capacity = int(args.get("capacity", 0))
    if capacity < 1:
        raise ValueError("capacity must be >= 1")
    top_k = max(1, int(args.get("top_k", min(capacity, 5))))

    exact = Counter(items)
    exact_top = sorted(exact.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
    exact_keys = {k for k, _ in exact_top}

    ss = space_saving_topk({"items": items, "capacity": capacity, "top_k": top_k})
    mg = misra_gries_topk({"items": items, "capacity": capacity, "top_k": top_k})

    ss_keys = {e["key"] for e in ss["top_items"]}
    mg_keys = {e["key"] for e in mg["top_items"]}
    ss_max_err = max((abs(e["est_count"] - exact[e["key"]]) for e in ss["top_items"]), default=0)
    mg_max_err = max((abs(e["lower_count"] - exact[e["key"]]) for e in mg["top_items"]), default=0)

    return {
        "total_items": len(items),
        "distinct_items": len(exact),
        "exact_top": [{"key": k, "count": c} for k, c in exact_top],
        "space_saving": {
            "recall": round(len(ss_keys & exact_keys) / len(exact_keys), 4) if exact_keys else 1.0,
            "max_abs_error": ss_max_err,
            "theoretical_bound": ss["max_error_bound"],
        },
        "misra_gries": {
            "recall": round(len(mg_keys & exact_keys) / len(exact_keys), 4) if exact_keys else 1.0,
            "max_abs_error": mg_max_err,
            "theoretical_bound": mg["max_error_bound"],
        },
    }


def detect_burst_keys(args: dict[str, Any]) -> dict[str, Any]:
    """Identify keys surging in share between baseline and current windows."""
    base_items = _norm_items(args.get("baseline_items"))
    cur_items = _norm_items(args.get("current_items"))
    min_ratio = float(args.get("min_ratio", 2.0))
    min_count = max(1, int(args.get("min_current_count", 2)))

    base_c = Counter(base_items)
    cur_c = Counter(cur_items)
    base_n = len(base_items)
    cur_n = len(cur_items)

    bursts: list[dict[str, Any]] = []
    for key, cnt in cur_c.items():
        if cnt < min_count:
            continue
        cur_share = cnt / cur_n
        base_share = (base_c.get(key, 0) / base_n) if base_n else 0.0
        if base_share == 0.0:
            ratio = float("inf")
            is_new = True
        else:
            ratio = cur_share / base_share
            is_new = False
        if is_new or ratio >= min_ratio:
            bursts.append(
                {
                    "key": key,
                    "baseline_count": base_c.get(key, 0),
                    "current_count": cnt,
                    "current_share": round(cur_share, 4),
                    "surge_ratio": None if is_new else round(ratio, 2),
                    "is_new_key": is_new,
                }
            )

    bursts.sort(key=lambda b: (-b["current_count"], b["key"]))
    return {"burst_count": len(bursts), "bursts": bursts}


def size_sketch_counters(args: dict[str, Any]) -> dict[str, Any]:
    """Compute required counters and bytes for a relative error bound epsilon."""
    epsilon = float(args.get("epsilon", 0.0))
    if not 0.0 < epsilon < 1.0:
        raise ValueError("epsilon must be within (0, 1)")
    bytes_per = max(1, int(args.get("bytes_per_counter", 48)))
    counters = int(math.ceil(1.0 / epsilon))
    total_bytes = counters * bytes_per
    return {
        "epsilon": epsilon,
        "recommended_counters": counters,
        "bytes_per_counter": bytes_per,
        "estimated_bytes": total_bytes,
        "estimated_kib": round(total_bytes / 1024.0, 2),
    }


_DISPATCH = {
    "space_saving_topk": space_saving_topk,
    "misra_gries_topk": misra_gries_topk,
    "compare_exact_vs_sketch": compare_exact_vs_sketch,
    "detect_burst_keys": detect_burst_keys,
    "size_sketch_counters": size_sketch_counters,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with uniform response envelope."""
    handler = _DISPATCH.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments or {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description=PLUGIN_ID)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
