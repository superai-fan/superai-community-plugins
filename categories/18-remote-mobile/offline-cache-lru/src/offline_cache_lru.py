"""Mobile offline cache eviction simulator comparing LRU, LFU, FIFO, and S3-FIFO (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import OrderedDict, deque
from typing import Any

PLUGIN_ID = "superai-offline-cache-lru"

_POLICIES = ("lru", "lfu", "fifo", "s3_fifo")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_cache_policy",
        "description": "Replay an access trace under lru, lfu, fifo, or s3_fifo within capacity_bytes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array", "items": {"type": "object"}},
                "capacity_bytes": {"type": "integer"},
                "policy": {"type": "string", "enum": list(_POLICIES)},
            },
            "required": ["trace", "capacity_bytes"],
        },
    },
    {
        "name": "compare_cache_policies",
        "description": "Compare lru, lfu, fifo, and s3_fifo policies on the same access trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array", "items": {"type": "object"}},
                "capacity_bytes": {"type": "integer"},
                "optimize_for": {"type": "string", "enum": ["hit_rate", "byte_hit_ratio"]},
            },
            "required": ["trace", "capacity_bytes"],
        },
    },
    {
        "name": "sweep_cache_capacity",
        "description": "Evaluate hit rates across multiple capacity_bytes values for a chosen policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array", "items": {"type": "object"}},
                "capacities_bytes": {"type": "array", "items": {"type": "integer"}},
                "policy": {"type": "string", "enum": list(_POLICIES)},
            },
            "required": ["trace", "capacities_bytes"],
        },
    },
    {
        "name": "profile_access_trace",
        "description": "Summarize working-set bytes, hot-key concentration, and one-hit-wonder ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["trace"],
        },
    },
]


def _normalize_trace(trace: list[dict[str, Any]]) -> list[tuple[str, int]]:
    if not isinstance(trace, list):
        raise ValueError("trace must be a list")
    out: list[tuple[str, int]] = []
    for idx, item in enumerate(trace):
        if not isinstance(item, dict) or "key" not in item:
            raise ValueError(f"trace[{idx}] must include key")
        key = str(item["key"]).strip()
        size = int(item.get("bytes", 1))
        if not key or size < 1:
            raise ValueError(f"trace[{idx}] requires non-empty key and bytes >= 1")
        out.append((key, size))
    return out


def _sim_lru_or_fifo(events: list[tuple[str, int]], cap: int, move_on_hit: bool) -> tuple[int, int, int, int, int, int]:
    cache: OrderedDict[str, int] = OrderedDict()
    used = 0
    hits = 0
    hit_bytes = 0
    total_bytes = 0
    evictions = 0
    for key, size in events:
        total_bytes += size
        if key in cache:
            hits += 1
            hit_bytes += size
            if move_on_hit:
                cache.move_to_end(key)
            continue
        if size > cap:
            continue
        while used + size > cap and cache:
            _, evicted_sz = cache.popitem(last=False)
            used -= evicted_sz
            evictions += 1
        cache[key] = size
        used += size
    return hits, len(events) - hits, hit_bytes, total_bytes, evictions, used


def _sim_lfu(events: list[tuple[str, int]], cap: int) -> tuple[int, int, int, int, int, int]:
    sizes: dict[str, int] = {}
    freq: dict[str, int] = {}
    order: dict[str, int] = {}
    used = 0
    hits = 0
    hit_bytes = 0
    total_bytes = 0
    evictions = 0
    for tick, (key, size) in enumerate(events):
        total_bytes += size
        if key in sizes:
            hits += 1
            hit_bytes += size
            freq[key] += 1
            order[key] = tick
            continue
        if size > cap:
            continue
        while used + size > cap and sizes:
            victim = min(sizes.keys(), key=lambda k: (freq[k], order[k]))
            used -= sizes.pop(victim)
            freq.pop(victim, None)
            order.pop(victim, None)
            evictions += 1
        sizes[key] = size
        freq[key] = 1
        order[key] = tick
        used += size
    return hits, len(events) - hits, hit_bytes, total_bytes, evictions, used


def _sim_s3_fifo(events: list[tuple[str, int]], cap: int) -> tuple[int, int, int, int, int, int]:
    small_cap = max(1, int(cap * 0.2))
    main_cap = max(1, cap - small_cap)
    small: deque[str] = deque()
    main_q: deque[str] = deque()
    ghost: deque[str] = deque(maxlen=max(16, len(events)))
    ghost_set: set[str] = set()
    sizes: dict[str, int] = {}
    freq: dict[str, int] = {}
    small_bytes = 0
    main_bytes = 0
    hits = 0
    hit_bytes = 0
    total_bytes = 0
    evictions = 0

    def _evict_main() -> None:
        nonlocal main_bytes, evictions
        while main_q:
            cand = main_q.popleft()
            if freq.get(cand, 0) > 0:
                freq[cand] = max(0, freq[cand] - 1)
                main_q.append(cand)
            else:
                main_bytes -= sizes.pop(cand, 0)
                freq.pop(cand, None)
                evictions += 1
                break

    def _evict_small() -> None:
        nonlocal small_bytes, main_bytes, evictions
        while small:
            cand = small.popleft()
            sz = sizes.get(cand, 0)
            small_bytes -= sz
            if freq.get(cand, 0) > 0:
                freq[cand] = 0
                while main_bytes + sz > main_cap and main_q:
                    _evict_main()
                if sz <= main_cap:
                    main_q.append(cand)
                    main_bytes += sz
                else:
                    sizes.pop(cand, None)
                    freq.pop(cand, None)
                    evictions += 1
            else:
                sizes.pop(cand, None)
                freq.pop(cand, None)
                evictions += 1
                if ghost.maxlen and len(ghost) == ghost.maxlen:
                    ghost_set.discard(ghost[0])
                ghost.append(cand)
                ghost_set.add(cand)
                break

    for key, size in events:
        total_bytes += size
        if key in sizes:
            hits += 1
            hit_bytes += size
            freq[key] = min(3, freq.get(key, 0) + 1)
            continue
        if size > cap:
            continue
        while small_bytes + main_bytes + size > cap:
            if small and small_bytes >= small_cap:
                _evict_small()
            elif main_q:
                _evict_main()
            elif small:
                _evict_small()
            else:
                break
        if key in ghost_set and size <= main_cap:
            ghost_set.discard(key)
            main_q.append(key)
            main_bytes += size
            sizes[key] = size
            freq[key] = 0
        else:
            small.append(key)
            small_bytes += size
            sizes[key] = size
            freq[key] = 0

    return hits, len(events) - hits, hit_bytes, total_bytes, evictions, small_bytes + main_bytes


def simulate_cache_policy(
    trace: list[dict[str, Any]],
    capacity_bytes: int,
    policy: str = "lru",
) -> dict[str, Any]:
    """Replay an access trace under the chosen eviction policy."""
    if isinstance(capacity_bytes, bool) or not isinstance(capacity_bytes, int) or capacity_bytes < 1:
        raise ValueError("capacity_bytes must be a positive integer")
    if policy not in _POLICIES:
        raise ValueError(f"policy must be one of {_POLICIES}")
    events = _normalize_trace(trace)
    if policy == "lru":
        hits, misses, hit_b, tot_b, evicts, occ = _sim_lru_or_fifo(events, capacity_bytes, move_on_hit=True)
    elif policy == "fifo":
        hits, misses, hit_b, tot_b, evicts, occ = _sim_lru_or_fifo(events, capacity_bytes, move_on_hit=False)
    elif policy == "lfu":
        hits, misses, hit_b, tot_b, evicts, occ = _sim_lfu(events, capacity_bytes)
    else:
        hits, misses, hit_b, tot_b, evicts, occ = _sim_s3_fifo(events, capacity_bytes)

    total = len(events)
    hit_rate = round((hits / total) * 100.0, 2) if total > 0 else 0.0
    byte_hit = round((hit_b / tot_b) * 100.0, 2) if tot_b > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "policy": policy,
        "capacity_bytes": capacity_bytes,
        "lookup_count": total,
        "hits": hits,
        "misses": misses,
        "hit_rate_pct": hit_rate,
        "byte_hit_ratio_pct": byte_hit,
        "evictions": evicts,
        "final_occupancy_bytes": occ,
    }


def compare_cache_policies(
    trace: list[dict[str, Any]],
    capacity_bytes: int,
    optimize_for: str = "hit_rate",
) -> dict[str, Any]:
    """Benchmark all four cache policies and pick the top performer."""
    if optimize_for not in {"hit_rate", "byte_hit_ratio"}:
        raise ValueError("optimize_for must be hit_rate or byte_hit_ratio")
    metric_key = "hit_rate_pct" if optimize_for == "hit_rate" else "byte_hit_ratio_pct"
    rows = [simulate_cache_policy(trace, capacity_bytes, policy=p) for p in _POLICIES]
    rows.sort(key=lambda r: (r[metric_key], r["byte_hit_ratio_pct"]), reverse=True)
    return {
        "plugin_id": PLUGIN_ID,
        "capacity_bytes": capacity_bytes,
        "optimize_for": optimize_for,
        "recommended_policy": rows[0]["policy"],
        "rankings": rows,
    }


def sweep_cache_capacity(
    trace: list[dict[str, Any]],
    capacities_bytes: list[int],
    policy: str = "lru",
) -> dict[str, Any]:
    """Evaluate a cache policy across multiple byte capacities."""
    if not isinstance(capacities_bytes, list) or not capacities_bytes:
        raise ValueError("capacities_bytes must be a non-empty list")
    curve = []
    for cap in sorted(int(c) for c in capacities_bytes):
        sim = simulate_cache_policy(trace, cap, policy=policy)
        curve.append({
            "capacity_bytes": cap,
            "hit_rate_pct": sim["hit_rate_pct"],
            "byte_hit_ratio_pct": sim["byte_hit_ratio_pct"],
            "evictions": sim["evictions"],
        })
    return {"plugin_id": PLUGIN_ID, "policy": policy, "curve": curve}


def profile_access_trace(trace: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize distinct keys, working-set bytes, and hot-key skew."""
    events = _normalize_trace(trace)
    counts: dict[str, int] = {}
    key_bytes: dict[str, int] = {}
    for key, size in events:
        counts[key] = counts.get(key, 0) + 1
        key_bytes[key] = size

    unique_keys = len(counts)
    working_set = sum(key_bytes.values())
    one_hit = sum(1 for c in counts.values() if c == 1)
    top_n = max(1, int(round(unique_keys * 0.2))) if unique_keys > 0 else 0
    top_hits = sum(sorted(counts.values(), reverse=True)[:top_n]) if top_n > 0 else 0
    return {
        "plugin_id": PLUGIN_ID,
        "lookup_count": len(events),
        "unique_keys": unique_keys,
        "working_set_bytes": working_set,
        "one_hit_wonder_pct": round((one_hit / unique_keys) * 100.0, 2) if unique_keys > 0 else 0.0,
        "top_20pct_share_pct": round((top_hits / len(events)) * 100.0, 2) if events else 0.0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for offline-cache-lru."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "simulate_cache_policy":
        return simulate_cache_policy(**args)
    if name == "compare_cache_policies":
        return compare_cache_policies(**args)
    if name == "sweep_cache_capacity":
        return sweep_cache_capacity(**args)
    if name == "profile_access_trace":
        return profile_access_trace(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Mobile offline cache eviction policy simulator.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
