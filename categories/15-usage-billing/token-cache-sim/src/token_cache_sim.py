"""Prefix Cache TTL & Hit-Rate Cost Simulator (superai-token-cache-sim).

Pure Python 3.12 stdlib MCP plugin simulating prompt prefix cache TTL policies
(5m, 1h, custom) over discrete request arrivals, balancing cache-write
surcharges against read discounts.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-token-cache-sim"

DEFAULT_POLICIES: list[dict[str, Any]] = [
    {"name": "ttl_5m", "ttl_seconds": 300, "write_multiplier": 1.25, "read_multiplier": 0.10, "refresh_on_hit": True},
    {"name": "ttl_1h", "ttl_seconds": 3600, "write_multiplier": 2.00, "read_multiplier": 0.10, "refresh_on_hit": True},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_cache_ttl",
        "description": (
            "Replay request arrival events against a prefix cache TTL policy, "
            "computing hit rate, writes, reads, and net USD savings vs uncached baseline."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "ttl_seconds": {"type": "number", "exclusiveMinimum": 0, "default": 300},
                "input_cost_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
                "write_multiplier": {"type": "number", "minimum": 1.0, "default": 1.25},
                "read_multiplier": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.1},
                "refresh_on_hit": {"type": "boolean", "default": True},
                "min_cacheable_tokens": {"type": "integer", "minimum": 0, "default": 1024},
            },
            "required": ["events"],
        },
    },
    {
        "name": "compare_ttl_policies",
        "description": (
            "Compare multiple prefix cache TTL policies (e.g., 5m vs 1h) on the "
            "same request arrival trace."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "policies": {"type": "array", "items": {"type": "object"}},
                "input_cost_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
                "min_cacheable_tokens": {"type": "integer", "minimum": 0, "default": 1024},
            },
            "required": ["events"],
        },
    },
    {
        "name": "solve_breakeven_hits",
        "description": (
            "Calculate the minimum cache-read hits required per cache write to "
            "break even given write surcharge and read discount multipliers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "write_multiplier": {"type": "number", "minimum": 1.0, "default": 1.25},
                "read_multiplier": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.1},
                "prefix_tokens": {"type": "integer", "minimum": 1, "default": 4096},
                "input_cost_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
            },
        },
    },
    {
        "name": "simulate_burst_pattern",
        "description": (
            "Generate a synthetic burst-and-idle traffic pattern and benchmark "
            "multiple TTL policies."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "bursts": {"type": "integer", "minimum": 1, "default": 4},
                "requests_per_burst": {"type": "integer", "minimum": 1, "default": 10},
                "intra_burst_gap_seconds": {"type": "number", "minimum": 0, "default": 10},
                "idle_gap_seconds": {"type": "number", "minimum": 0, "default": 900},
                "prefix_tokens": {"type": "integer", "minimum": 1, "default": 8192},
                "suffix_tokens": {"type": "integer", "minimum": 0, "default": 400},
                "input_cost_per_1m": {"type": "number", "minimum": 0, "default": 3.0},
                "policies": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def simulate_cache_ttl(
    events: list[dict[str, Any]],
    ttl_seconds: float = 300.0,
    input_cost_per_1m: float = 3.0,
    write_multiplier: float = 1.25,
    read_multiplier: float = 0.10,
    refresh_on_hit: bool = True,
    min_cacheable_tokens: int = 1024,
) -> dict[str, Any]:
    """Simulate a prefix cache TTL policy across timestamped request events."""
    if not isinstance(events, list) or not events:
        raise ValueError("'events' must be a non-empty list.")
    ttl = _num(ttl_seconds, "ttl_seconds", minimum=0.001)
    price = _num(input_cost_per_1m, "input_cost_per_1m", minimum=0.0)
    w_mult = _num(write_multiplier, "write_multiplier", minimum=1.0)
    r_mult = _num(read_multiplier, "read_multiplier", minimum=0.0, maximum=1.0)
    min_tok = int(_num(min_cacheable_tokens, "min_cacheable_tokens", minimum=0))

    normalized: list[tuple[float, int, str, float, float]] = []
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object.")
        ts = _num(ev.get("ts_seconds", idx), f"events[{idx}].ts_seconds", minimum=0.0)
        key = str(ev.get("prefix_key", "default"))
        p_tok = _num(ev.get("prefix_tokens", 0), f"events[{idx}].prefix_tokens", minimum=0.0)
        s_tok = _num(ev.get("suffix_tokens", 0), f"events[{idx}].suffix_tokens", minimum=0.0)
        normalized.append((ts, idx, key, p_tok, s_tok))
    normalized.sort(key=lambda item: (item[0], item[1]))

    cache_expiry: dict[str, float] = {}
    hits = 0
    misses = 0
    bypassed = 0
    baseline_tokens = 0.0
    weighted_billable_tokens = 0.0
    write_tokens = 0.0
    read_tokens = 0.0

    for ts, _, key, p_tok, s_tok in normalized:
        baseline_tokens += p_tok + s_tok
        if p_tok < min_tok:
            bypassed += 1
            weighted_billable_tokens += p_tok + s_tok
            continue

        expiry = cache_expiry.get(key)
        if expiry is not None and ts <= expiry:
            hits += 1
            read_tokens += p_tok
            weighted_billable_tokens += p_tok * r_mult + s_tok
            if refresh_on_hit:
                cache_expiry[key] = ts + ttl
        else:
            misses += 1
            write_tokens += p_tok
            weighted_billable_tokens += p_tok * w_mult + s_tok
            cache_expiry[key] = ts + ttl

    cacheable = hits + misses
    hit_rate = (hits / cacheable) if cacheable > 0 else 0.0
    baseline_cost = (baseline_tokens / 1_000_000.0) * price
    cached_cost = (weighted_billable_tokens / 1_000_000.0) * price
    net_savings = baseline_cost - cached_cost
    savings_pct = (net_savings / baseline_cost * 100.0) if baseline_cost > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "ttl_seconds": ttl,
        "write_multiplier": w_mult,
        "read_multiplier": r_mult,
        "refresh_on_hit": refresh_on_hit,
        "requests_total": len(normalized),
        "cache_hits": hits,
        "cache_misses_writes": misses,
        "bypassed_below_min_tokens": bypassed,
        "hit_rate_pct": round(hit_rate * 100.0, 2),
        "write_tokens": round(write_tokens, 0),
        "read_tokens": round(read_tokens, 0),
        "baseline_cost_usd": round(baseline_cost, 6),
        "cached_cost_usd": round(cached_cost, 6),
        "net_savings_usd": round(net_savings, 6),
        "savings_pct": round(savings_pct, 2),
    }


def compare_ttl_policies(
    events: list[dict[str, Any]],
    policies: list[dict[str, Any]] | None = None,
    input_cost_per_1m: float = 3.0,
    min_cacheable_tokens: int = 1024,
) -> dict[str, Any]:
    """Benchmark multiple cache TTL policies on the same arrival trace."""
    catalog = policies if policies else DEFAULT_POLICIES
    if not catalog:
        raise ValueError("'policies' must be non-empty.")

    results: list[dict[str, Any]] = []
    for pol in catalog:
        sim = simulate_cache_ttl(
            events=events,
            ttl_seconds=float(pol.get("ttl_seconds", 300)),
            input_cost_per_1m=input_cost_per_1m,
            write_multiplier=float(pol.get("write_multiplier", 1.25)),
            read_multiplier=float(pol.get("read_multiplier", 0.10)),
            refresh_on_hit=bool(pol.get("refresh_on_hit", True)),
            min_cacheable_tokens=min_cacheable_tokens,
        )
        results.append(
            {
                "policy": str(pol.get("name", f"ttl_{int(sim['ttl_seconds'])}s")),
                "ttl_seconds": sim["ttl_seconds"],
                "hit_rate_pct": sim["hit_rate_pct"],
                "cached_cost_usd": sim["cached_cost_usd"],
                "net_savings_usd": sim["net_savings_usd"],
                "savings_pct": sim["savings_pct"],
                "cache_writes": sim["cache_misses_writes"],
                "cache_hits": sim["cache_hits"],
            }
        )

    best = min(results, key=lambda item: item["cached_cost_usd"])
    baseline = simulate_cache_ttl(events, ttl_seconds=1.0, input_cost_per_1m=input_cost_per_1m, min_cacheable_tokens=min_cacheable_tokens)["baseline_cost_usd"]
    return {
        "plugin_id": PLUGIN_ID,
        "baseline_uncached_cost_usd": baseline,
        "recommended_policy": best["policy"] if best["net_savings_usd"] > 0 else "no_cache",
        "policies": results,
    }


def solve_breakeven_hits(
    write_multiplier: float = 1.25,
    read_multiplier: float = 0.10,
    prefix_tokens: int = 4096,
    input_cost_per_1m: float = 3.0,
) -> dict[str, Any]:
    """Calculate minimum cache hits per write required to break even."""
    w_mult = _num(write_multiplier, "write_multiplier", minimum=1.0)
    r_mult = _num(read_multiplier, "read_multiplier", minimum=0.0, maximum=1.0)
    p_tok = int(_num(prefix_tokens, "prefix_tokens", minimum=1))
    price = _num(input_cost_per_1m, "input_cost_per_1m", minimum=0.0)

    surcharge = w_mult - 1.0
    savings_per_hit = 1.0 - r_mult
    if surcharge == 0.0:
        min_hits_exact = 0.0
    elif savings_per_hit <= 0.0:
        min_hits_exact = float("inf")
    else:
        min_hits_exact = surcharge / savings_per_hit

    min_hits_int = int(math.ceil(min_hits_exact)) if math.isfinite(min_hits_exact) else None
    prefix_base_cost = (p_tok / 1_000_000.0) * price
    return {
        "plugin_id": PLUGIN_ID,
        "write_multiplier": w_mult,
        "read_multiplier": r_mult,
        "write_surcharge_fraction": round(surcharge, 4),
        "read_discount_fraction": round(savings_per_hit, 4),
        "exact_breakeven_hits": round(min_hits_exact, 4) if math.isfinite(min_hits_exact) else None,
        "min_integer_hits_to_profit": min_hits_int,
        "write_surcharge_usd_per_prefix": round(prefix_base_cost * surcharge, 6),
        "read_savings_usd_per_hit": round(prefix_base_cost * savings_per_hit, 6),
    }


def simulate_burst_pattern(
    bursts: int = 4,
    requests_per_burst: int = 10,
    intra_burst_gap_seconds: float = 10.0,
    idle_gap_seconds: float = 900.0,
    prefix_tokens: int = 8192,
    suffix_tokens: int = 400,
    input_cost_per_1m: float = 3.0,
    policies: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate a synthetic burst-and-idle arrival trace and compare TTL policies."""
    n_bursts = int(_num(bursts, "bursts", minimum=1))
    per_burst = int(_num(requests_per_burst, "requests_per_burst", minimum=1))
    intra = _num(intra_burst_gap_seconds, "intra_burst_gap_seconds", minimum=0.0)
    idle = _num(idle_gap_seconds, "idle_gap_seconds", minimum=0.0)
    p_tok = int(_num(prefix_tokens, "prefix_tokens", minimum=1))
    s_tok = int(_num(suffix_tokens, "suffix_tokens", minimum=0))

    events: list[dict[str, Any]] = []
    clock = 0.0
    for b in range(n_bursts):
        for r in range(per_burst):
            events.append({"ts_seconds": clock, "prefix_key": "shared_sys", "prefix_tokens": p_tok, "suffix_tokens": s_tok})
            if r < per_burst - 1:
                clock += intra
        if b < n_bursts - 1:
            clock += idle

    comparison = compare_ttl_policies(events=events, policies=policies, input_cost_per_1m=input_cost_per_1m)
    return {
        "plugin_id": PLUGIN_ID,
        "synthetic_requests": len(events),
        "total_duration_seconds": round(clock, 2),
        "idle_gap_seconds": idle,
        "comparison": comparison,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "simulate_cache_ttl":
        return simulate_cache_ttl(
            events=args.get("events", []),
            ttl_seconds=float(args.get("ttl_seconds", 300.0)),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
            write_multiplier=float(args.get("write_multiplier", 1.25)),
            read_multiplier=float(args.get("read_multiplier", 0.10)),
            refresh_on_hit=bool(args.get("refresh_on_hit", True)),
            min_cacheable_tokens=int(args.get("min_cacheable_tokens", 1024)),
        )
    if name == "compare_ttl_policies":
        return compare_ttl_policies(
            events=args.get("events", []),
            policies=args.get("policies"),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
            min_cacheable_tokens=int(args.get("min_cacheable_tokens", 1024)),
        )
    if name == "solve_breakeven_hits":
        return solve_breakeven_hits(
            write_multiplier=float(args.get("write_multiplier", 1.25)),
            read_multiplier=float(args.get("read_multiplier", 0.10)),
            prefix_tokens=int(args.get("prefix_tokens", 4096)),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
        )
    if name == "simulate_burst_pattern":
        return simulate_burst_pattern(
            bursts=int(args.get("bursts", 4)),
            requests_per_burst=int(args.get("requests_per_burst", 10)),
            intra_burst_gap_seconds=float(args.get("intra_burst_gap_seconds", 10.0)),
            idle_gap_seconds=float(args.get("idle_gap_seconds", 900.0)),
            prefix_tokens=int(args.get("prefix_tokens", 8192)),
            suffix_tokens=int(args.get("suffix_tokens", 400)),
            input_cost_per_1m=float(args.get("input_cost_per_1m", 3.0)),
            policies=args.get("policies"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Prefix Cache TTL & Hit-Rate Cost Simulator CLI")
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
