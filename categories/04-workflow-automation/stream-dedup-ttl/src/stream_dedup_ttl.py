"""Pure-stdlib sliding-window event deduplicator and TTL memory simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import OrderedDict
from typing import Any

PLUGIN_ID = "superai-stream-dedup-ttl"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_dedup_window",
        "description": "Replay timestamped events through a bounded TTL deduplication cache.",
        "input_schema": {
            "type": "object",
            "required": ["events", "ttl_sec"],
            "properties": {
                "events": {"type": "array"},
                "ttl_sec": {"type": "number"},
                "max_entries": {"type": "integer"},
                "entry_bytes": {"type": "integer"},
            },
        },
    },
    {
        "name": "sweep_ttl_tradeoff",
        "description": "Evaluate duplicate catch rate and peak memory across candidate TTL values.",
        "input_schema": {
            "type": "object",
            "required": ["events", "ttl_candidates_sec"],
            "properties": {
                "events": {"type": "array"},
                "ttl_candidates_sec": {"type": "array"},
                "max_entries": {"type": "integer"},
                "entry_bytes": {"type": "integer"},
            },
        },
    },
    {
        "name": "size_dedup_memory",
        "description": "Estimate active keys and memory bytes for target EPS and TTL horizon.",
        "input_schema": {
            "type": "object",
            "required": ["events_per_sec", "ttl_sec"],
            "properties": {
                "events_per_sec": {"type": "number"},
                "ttl_sec": {"type": "number"},
                "entry_bytes": {"type": "integer"},
                "overhead_factor": {"type": "number"},
            },
        },
    },
    {
        "name": "profile_duplicate_lags",
        "description": "Compute inter-duplicate arrival lag quantiles and recommended TTL.",
        "input_schema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "events": {"type": "array"},
                "target_catch_rate": {"type": "number"},
            },
        },
    },
    {
        "name": "audit_dedup_policy",
        "description": "Audit deduplication window configuration for memory and escape hazards.",
        "input_schema": {
            "type": "object",
            "required": ["policy"],
            "properties": {
                "policy": {"type": "object"},
            },
        },
    },
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def _norm_events(raw_events: Any) -> list[tuple[str, float]]:
    if not isinstance(raw_events, list) or not raw_events:
        raise ValueError("events must be a non-empty list")
    out: list[tuple[str, float]] = []
    for idx, raw in enumerate(raw_events):
        if not isinstance(raw, dict) or raw.get("id") is None:
            raise ValueError(f"events[{idx}] must be an object with 'id'")
        out.append((str(raw["id"]), float(raw.get("ts", idx))))
    return out


def simulate_dedup_window(args: dict[str, Any]) -> dict[str, Any]:
    """Replay events through an OrderedDict TTL + LRU bounded dedup store."""
    events = _norm_events(args.get("events"))
    ttl_sec = float(args.get("ttl_sec", 0.0))
    if ttl_sec <= 0.0:
        raise ValueError("ttl_sec must be > 0")
    max_entries = args.get("max_entries")
    cap = int(max_entries) if max_entries is not None else None
    if cap is not None and cap < 1:
        raise ValueError("max_entries must be >= 1")
    entry_bytes = max(1, int(args.get("entry_bytes", 64)))

    cache: OrderedDict[str, float] = OrderedDict()
    ever_seen: set[str] = set()
    accepted = 0
    dups_caught = 0
    dups_escaped = 0
    ttl_expired = 0
    capacity_evicted = 0
    peak_entries = 0

    for eid, ts in events:
        # Expire entries older than ttl_sec relative to current event timestamp.
        while cache:
            oldest_key, oldest_ts = next(iter(cache.items()))
            if ts - oldest_ts > ttl_sec:
                cache.popitem(last=False)
                ttl_expired += 1
            else:
                break

        if eid in cache:
            dups_caught += 1
            cache.move_to_end(eid)
            cache[eid] = ts
        else:
            if eid in ever_seen:
                dups_escaped += 1
            else:
                ever_seen.add(eid)
            accepted += 1
            cache[eid] = ts
            if cap is not None and len(cache) > cap:
                cache.popitem(last=False)
                capacity_evicted += 1
        peak_entries = max(peak_entries, len(cache))

    total_true_dups = dups_caught + dups_escaped
    catch_rate = dups_caught / total_true_dups if total_true_dups > 0 else 1.0
    escape_rate = dups_escaped / total_true_dups if total_true_dups > 0 else 0.0
    return {
        "total_events": len(events),
        "unique_keys": len(ever_seen),
        "accepted_count": accepted,
        "duplicates_caught": dups_caught,
        "duplicates_escaped": dups_escaped,
        "duplicate_catch_rate": round(catch_rate, 4),
        "duplicate_escape_rate": round(escape_rate, 4),
        "ttl_expired_count": ttl_expired,
        "capacity_evicted_count": capacity_evicted,
        "peak_entries": peak_entries,
        "peak_memory_bytes": peak_entries * entry_bytes,
        "final_entries": len(cache),
    }


def sweep_ttl_tradeoff(args: dict[str, Any]) -> dict[str, Any]:
    """Evaluate duplicate catch rate and memory footprint across TTL candidates."""
    candidates = args.get("ttl_candidates_sec")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("ttl_candidates_sec must be a non-empty list")
    curve: list[dict[str, Any]] = []
    for raw_ttl in sorted({float(t) for t in candidates}):
        res = simulate_dedup_window(
            {
                "events": args.get("events"),
                "ttl_sec": raw_ttl,
                "max_entries": args.get("max_entries"),
                "entry_bytes": args.get("entry_bytes", 64),
            }
        )
        curve.append(
            {
                "ttl_sec": raw_ttl,
                "duplicate_catch_rate": res["duplicate_catch_rate"],
                "duplicates_escaped": res["duplicates_escaped"],
                "peak_entries": res["peak_entries"],
                "peak_memory_bytes": res["peak_memory_bytes"],
            }
        )
    best = min(curve, key=lambda r: (-r["duplicate_catch_rate"], r["peak_memory_bytes"]))
    return {"recommended_ttl_sec": best["ttl_sec"], "curve": curve}


def size_dedup_memory(args: dict[str, Any]) -> dict[str, Any]:
    """Calculate steady-state memory required for a TTL dedup table."""
    eps = float(args.get("events_per_sec", 0.0))
    ttl_sec = float(args.get("ttl_sec", 0.0))
    entry_bytes = max(1, int(args.get("entry_bytes", 64)))
    overhead = float(args.get("overhead_factor", 1.35))
    if eps <= 0.0 or ttl_sec <= 0.0 or overhead < 1.0:
        raise ValueError("require events_per_sec > 0, ttl_sec > 0, overhead_factor >= 1")

    active_keys = int(math.ceil(eps * ttl_sec))
    raw_bytes = active_keys * entry_bytes
    total_bytes = int(math.ceil(raw_bytes * overhead))
    return {
        "events_per_sec": eps,
        "ttl_sec": ttl_sec,
        "estimated_active_keys": active_keys,
        "raw_bytes": raw_bytes,
        "total_bytes_with_overhead": total_bytes,
        "total_mib": round(total_bytes / (1024 * 1024), 3),
    }


def profile_duplicate_lags(args: dict[str, Any]) -> dict[str, Any]:
    """Measure lag between repeated occurrences of the same event id."""
    events = _norm_events(args.get("events"))
    target_rate = float(args.get("target_catch_rate", 0.99))
    if not 0.5 <= target_rate <= 1.0:
        raise ValueError("target_catch_rate must be in [0.5, 1.0]")

    last_seen: dict[str, float] = {}
    lags: list[float] = []
    for eid, ts in events:
        if eid in last_seen:
            lags.append(max(0.0, ts - last_seen[eid]))
        last_seen[eid] = ts

    recommended = _percentile(lags, target_rate * 100.0) if lags else 0.0
    return {
        "total_events": len(events),
        "duplicate_pairs": len(lags),
        "p50_lag_sec": round(_percentile(lags, 50.0), 2),
        "p95_lag_sec": round(_percentile(lags, 95.0), 2),
        "max_lag_sec": round(max(lags), 2) if lags else 0.0,
        "recommended_ttl_sec": round(recommended, 2),
    }


def audit_dedup_policy(args: dict[str, Any]) -> dict[str, Any]:
    """Audit TTL deduplication policy for unbounded memory or short-window escapes."""
    pol = args.get("policy")
    if not isinstance(pol, dict):
        raise ValueError("policy must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    ttl_sec = float(pol.get("ttl_sec", 0.0))
    if ttl_sec <= 0.0:
        findings.append({"severity": "high", "issue": "invalid_ttl", "detail": "ttl_sec must be > 0"})
        score -= 35
    elif ttl_sec < 60.0:
        findings.append({"severity": "medium", "issue": "short_ttl_window", "detail": "TTL < 60s risks missing retry duplicates"})
        score -= 16
    if not pol.get("max_entries"):
        findings.append({"severity": "high", "issue": "unbounded_dedup_store", "detail": "missing max_entries risks memory exhaustion"})
        score -= 28
    if not pol.get("hash_keys", False):
        findings.append({"severity": "low", "issue": "raw_key_storage", "detail": "hashing long event IDs reduces memory footprint"})
        score -= 8

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "simulate_dedup_window": simulate_dedup_window,
    "sweep_ttl_tradeoff": sweep_ttl_tradeoff,
    "size_dedup_memory": size_dedup_memory,
    "profile_duplicate_lags": profile_duplicate_lags,
    "audit_dedup_policy": audit_dedup_policy,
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
