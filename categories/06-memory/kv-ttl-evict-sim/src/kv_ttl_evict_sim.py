"""Pure-stdlib memory/cache eviction policy simulator (LRU, LFU, FIFO, TTL, ARC-lite)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, OrderedDict
from typing import Any

PLUGIN_ID = "superai-kv-ttl-evict-sim"

_VALID_POLICIES = ("lru", "lfu", "fifo", "ttl", "arc_lite")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_policy",
        "description": "Replay an access trace under lru, lfu, fifo, ttl, or arc_lite with capacity and optional TTL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array"},
                "capacity": {"type": "integer"},
                "policy": {"type": "string", "enum": list(_VALID_POLICIES)},
                "ttl_seconds": {"type": "number"},
            },
            "required": ["trace", "capacity"],
        },
    },
    {
        "name": "compare_policies",
        "description": "Compare multiple eviction policies on the same trace and recommend the best policy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array"},
                "capacity": {"type": "integer"},
                "policies": {"type": "array", "items": {"type": "string"}},
                "ttl_seconds": {"type": "number"},
            },
            "required": ["trace", "capacity"],
        },
    },
    {
        "name": "size_sweep",
        "description": "Sweep candidate cache capacities to find the smallest meeting a target hit ratio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array"},
                "policy": {"type": "string", "enum": list(_VALID_POLICIES)},
                "capacities": {"type": "array", "items": {"type": "integer"}},
                "target_hit_ratio": {"type": "number"},
                "ttl_seconds": {"type": "number"},
            },
            "required": ["trace"],
        },
    },
    {
        "name": "profile_trace",
        "description": "Summarize unique keys, hot keys, repeat ratio, and byte totals in an access trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array"},
                "top_k": {"type": "integer"},
            },
            "required": ["trace"],
        },
    },
    {
        "name": "explain_evictions",
        "description": "Return a capped log of eviction and TTL-expiration events during trace replay.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace": {"type": "array"},
                "capacity": {"type": "integer"},
                "policy": {"type": "string", "enum": list(_VALID_POLICIES)},
                "ttl_seconds": {"type": "number"},
                "limit": {"type": "integer"},
            },
            "required": ["trace", "capacity"],
        },
    },
]


def _normalize_trace(trace: list[Any]) -> list[dict[str, Any]]:
    """Normalize string or dict trace events into {key, ts, size} objects."""
    if not isinstance(trace, list) or not trace:
        raise ValueError("trace must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(trace):
        if isinstance(raw, str):
            key = raw.strip()
            if not key:
                raise ValueError(f"Empty key at trace index {idx}")
            out.append({"key": key, "ts": float(idx), "size": 1})
        elif isinstance(raw, dict):
            key = str(raw.get("key", raw.get("id", ""))).strip()
            if not key:
                raise ValueError(f"Trace entry {idx} requires 'key'")
            ts = float(raw.get("ts", raw.get("timestamp", idx)))
            size = max(1, int(raw.get("size", raw.get("bytes", 1))))
            out.append({"key": key, "ts": ts, "size": size})
        else:
            raise ValueError(f"Trace entry {idx} must be a string or object")
    return out


def _run_sim(
    events: list[dict[str, Any]],
    capacity: int,
    policy: str,
    ttl_seconds: float | None = None,
    record_limit: int = 0,
) -> dict[str, Any]:
    """Execute deterministic eviction policy simulation over normalized events."""
    if capacity < 1:
        raise ValueError("capacity must be a positive integer")
    if policy not in _VALID_POLICIES:
        raise ValueError(f"policy must be one of {list(_VALID_POLICIES)}")
    if ttl_seconds is not None and ttl_seconds <= 0:
        raise ValueError("ttl_seconds must be positive")

    hits = 0
    misses = 0
    cold_misses = 0
    capacity_misses = 0
    ttl_expirations = 0
    evictions = 0
    hit_bytes = 0
    total_bytes = 0
    seen_ever: set[str] = set()
    event_log: list[dict[str, Any]] = []

    def log(kind: str, key: str, ts: float, detail: str) -> None:
        if record_limit > 0 and len(event_log) < record_limit:
            event_log.append({"event": kind, "key": key, "ts": ts, "detail": detail})

    if policy in ("lru", "fifo", "ttl"):
        cache: OrderedDict[str, tuple[float, int]] = OrderedDict()
        for ev in events:
            key, ts, size = ev["key"], ev["ts"], ev["size"]
            total_bytes += size
            if ttl_seconds is not None:
                expired = [k for k, (ins_ts, _) in cache.items() if (ts - ins_ts) >= ttl_seconds]
                for ek in expired:
                    cache.pop(ek, None)
                    ttl_expirations += 1
                    log("ttl_expire", ek, ts, f"age>={ttl_seconds}")
            if key in cache:
                hits += 1
                hit_bytes += size
                if policy == "lru":
                    cache.move_to_end(key)
            else:
                misses += 1
                if key not in seen_ever:
                    cold_misses += 1
                else:
                    capacity_misses += 1
                seen_ever.add(key)
                if len(cache) >= capacity:
                    victim, _ = cache.popitem(last=False)
                    evictions += 1
                    log("evict", victim, ts, f"policy={policy}")
                cache[key] = (ts, size)
        final_size = len(cache)
    elif policy == "lfu":
        store: dict[str, tuple[int, float, int]] = {}
        freq_map: dict[str, int] = {}
        last_used: dict[str, float] = {}
        seq = 0
        for ev in events:
            seq += 1
            key, ts, size = ev["key"], ev["ts"], ev["size"]
            total_bytes += size
            if ttl_seconds is not None:
                expired = [k for k, (_, ins_ts, _) in store.items() if (ts - ins_ts) >= ttl_seconds]
                for ek in expired:
                    store.pop(ek, None)
                    freq_map.pop(ek, None)
                    last_used.pop(ek, None)
                    ttl_expirations += 1
                    log("ttl_expire", ek, ts, f"age>={ttl_seconds}")
            if key in store:
                hits += 1
                hit_bytes += size
                freq_map[key] += 1
                last_used[key] = float(seq)
            else:
                misses += 1
                if key not in seen_ever:
                    cold_misses += 1
                else:
                    capacity_misses += 1
                seen_ever.add(key)
                if len(store) >= capacity:
                    victim = min(store.keys(), key=lambda k: (freq_map[k], last_used[k], k))
                    store.pop(victim, None)
                    freq_map.pop(victim, None)
                    last_used.pop(victim, None)
                    evictions += 1
                    log("evict", victim, ts, "policy=lfu")
                store[key] = (size, ts, seq)
                freq_map[key] = 1
                last_used[key] = float(seq)
        final_size = len(store)
    else:
        # ARC-lite: T1 (recent), T2 (frequent), B1/B2 ghost lists, adaptive target p.
        t1: OrderedDict[str, float] = OrderedDict()
        t2: OrderedDict[str, float] = OrderedDict()
        b1: OrderedDict[str, None] = OrderedDict()
        b2: OrderedDict[str, None] = OrderedDict()
        p = 0

        def replace(in_b2: bool, ts: float) -> None:
            nonlocal evictions
            if t1 and (len(t1) > p or (in_b2 and len(t1) == p)):
                old, _ = t1.popitem(last=False)
                b1[old] = None
                if len(b1) > capacity:
                    b1.popitem(last=False)
                evictions += 1
                log("evict", old, ts, "arc_t1->b1")
            elif t2:
                old, _ = t2.popitem(last=False)
                b2[old] = None
                if len(b2) > capacity:
                    b2.popitem(last=False)
                evictions += 1
                log("evict", old, ts, "arc_t2->b2")

        for ev in events:
            key, ts, size = ev["key"], ev["ts"], ev["size"]
            total_bytes += size
            if ttl_seconds is not None:
                for lst in (t1, t2):
                    expired = [k for k, ins_ts in lst.items() if (ts - ins_ts) >= ttl_seconds]
                    for ek in expired:
                        lst.pop(ek, None)
                        ttl_expirations += 1
                        log("ttl_expire", ek, ts, f"age>={ttl_seconds}")
            if key in t1:
                hits += 1
                hit_bytes += size
                t1.pop(key)
                t2[key] = ts
            elif key in t2:
                hits += 1
                hit_bytes += size
                t2.move_to_end(key)
            else:
                misses += 1
                if key not in seen_ever:
                    cold_misses += 1
                else:
                    capacity_misses += 1
                seen_ever.add(key)
                if key in b1:
                    delta = 1 if len(b1) >= len(b2) else max(1, len(b2) // max(1, len(b1)))
                    p = min(capacity, p + delta)
                    if len(t1) + len(t2) >= capacity:
                        replace(False, ts)
                    b1.pop(key)
                    t2[key] = ts
                elif key in b2:
                    delta = 1 if len(b2) >= len(b1) else max(1, len(b1) // max(1, len(b2)))
                    p = max(0, p - delta)
                    if len(t1) + len(t2) >= capacity:
                        replace(True, ts)
                    b2.pop(key)
                    t2[key] = ts
                else:
                    if len(t1) + len(b1) >= capacity:
                        if len(t1) < capacity and b1:
                            b1.popitem(last=False)
                        elif len(t1) >= capacity:
                            old, _ = t1.popitem(last=False)
                            evictions += 1
                            log("evict", old, ts, "arc_t1_drop")
                    if len(t1) + len(t2) >= capacity:
                        replace(False, ts)
                    t1[key] = ts
        final_size = len(t1) + len(t2)

    total_reqs = len(events)
    return {
        "policy": policy,
        "capacity": capacity,
        "ttl_seconds": ttl_seconds,
        "total_requests": total_reqs,
        "hits": hits,
        "misses": misses,
        "hit_ratio": round(hits / total_reqs, 4),
        "byte_hit_ratio": round(hit_bytes / max(1, total_bytes), 4),
        "cold_misses": cold_misses,
        "cold_miss_rate": round(cold_misses / total_reqs, 4),
        "capacity_misses": capacity_misses,
        "ttl_expirations": ttl_expirations,
        "evictions": evictions,
        "eviction_churn": round(evictions / total_reqs, 4),
        "final_entries": final_size,
        "event_log": event_log,
    }


def simulate_policy(
    trace: list[Any],
    capacity: int,
    policy: str = "lru",
    ttl_seconds: float | None = None,
) -> dict[str, Any]:
    """Run one eviction policy simulation and return telemetry without verbose event log."""
    events = _normalize_trace(trace)
    res = _run_sim(events, capacity=capacity, policy=policy, ttl_seconds=ttl_seconds, record_limit=0)
    res.pop("event_log", None)
    return res


def compare_policies(
    trace: list[Any],
    capacity: int,
    policies: list[str] | None = None,
    ttl_seconds: float | None = None,
) -> dict[str, Any]:
    """Compare eviction policies side-by-side and recommend the strongest performer."""
    events = _normalize_trace(trace)
    chosen = list(policies) if policies else list(_VALID_POLICIES)
    rows = []
    for pol in chosen:
        res = _run_sim(events, capacity=capacity, policy=pol, ttl_seconds=ttl_seconds, record_limit=0)
        res.pop("event_log", None)
        rows.append(res)
    rows.sort(key=lambda r: (-r["hit_ratio"], r["eviction_churn"], r["policy"]))
    return {
        "capacity": capacity,
        "ttl_seconds": ttl_seconds,
        "total_requests": len(events),
        "recommended_policy": rows[0]["policy"],
        "comparison": rows,
    }


def size_sweep(
    trace: list[Any],
    policy: str = "lru",
    capacities: list[int] | None = None,
    target_hit_ratio: float = 0.7,
    ttl_seconds: float | None = None,
) -> dict[str, Any]:
    """Sweep cache capacities to locate the smallest size meeting target_hit_ratio."""
    events = _normalize_trace(trace)
    caps = sorted({int(c) for c in (capacities or [2, 4, 8, 16, 32]) if int(c) >= 1})
    if not caps:
        raise ValueError("capacities must contain at least one positive integer")
    points = []
    for cap in caps:
        res = _run_sim(events, capacity=cap, policy=policy, ttl_seconds=ttl_seconds, record_limit=0)
        points.append({
            "capacity": cap,
            "hit_ratio": res["hit_ratio"],
            "byte_hit_ratio": res["byte_hit_ratio"],
            "evictions": res["evictions"],
            "meets_target": res["hit_ratio"] >= target_hit_ratio,
        })
    passing = [p for p in points if p["meets_target"]]
    rec = passing[0]["capacity"] if passing else None
    return {
        "policy": policy,
        "target_hit_ratio": target_hit_ratio,
        "recommended_capacity": rec,
        "sweep": points,
    }


def profile_trace(trace: list[Any], top_k: int = 10) -> dict[str, Any]:
    """Profile key cardinality, repetition rate, hot keys, and byte totals."""
    events = _normalize_trace(trace)
    counts = Counter(e["key"] for e in events)
    unique = len(counts)
    total = len(events)
    total_bytes = sum(e["size"] for e in events)
    hot = [{"key": k, "count": c, "share": round(c / total, 4)} for k, c in counts.most_common(max(1, int(top_k)))]
    return {
        "total_requests": total,
        "unique_keys": unique,
        "repeat_ratio": round(1.0 - (unique / total), 4),
        "total_bytes": total_bytes,
        "avg_entry_bytes": round(total_bytes / total, 2),
        "top_keys": hot,
    }


def explain_evictions(
    trace: list[Any],
    capacity: int,
    policy: str = "lru",
    ttl_seconds: float | None = None,
    limit: int = 30,
) -> dict[str, Any]:
    """Return a capped list of eviction and TTL expiration events."""
    events = _normalize_trace(trace)
    res = _run_sim(events, capacity=capacity, policy=policy, ttl_seconds=ttl_seconds, record_limit=max(1, int(limit)))
    return {
        "policy": policy,
        "capacity": capacity,
        "ttl_seconds": ttl_seconds,
        "evictions": res["evictions"],
        "ttl_expirations": res["ttl_expirations"],
        "events": res["event_log"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "simulate_policy":
            result = simulate_policy(
                args["trace"],
                int(args["capacity"]),
                policy=str(args.get("policy", "lru")),
                ttl_seconds=float(args["ttl_seconds"]) if args.get("ttl_seconds") is not None else None,
            )
        elif tool_name == "compare_policies":
            result = compare_policies(
                args["trace"],
                int(args["capacity"]),
                policies=args.get("policies"),
                ttl_seconds=float(args["ttl_seconds"]) if args.get("ttl_seconds") is not None else None,
            )
        elif tool_name == "size_sweep":
            result = size_sweep(
                args["trace"],
                policy=str(args.get("policy", "lru")),
                capacities=args.get("capacities"),
                target_hit_ratio=float(args.get("target_hit_ratio", 0.7)),
                ttl_seconds=float(args["ttl_seconds"]) if args.get("ttl_seconds") is not None else None,
            )
        elif tool_name == "profile_trace":
            result = profile_trace(args["trace"], top_k=int(args.get("top_k", 10)))
        elif tool_name == "explain_evictions":
            result = explain_evictions(
                args["trace"],
                int(args["capacity"]),
                policy=str(args.get("policy", "lru")),
                ttl_seconds=float(args["ttl_seconds"]) if args.get("ttl_seconds") is not None else None,
                limit=int(args.get("limit", 30)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Memory cache eviction policy simulator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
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
