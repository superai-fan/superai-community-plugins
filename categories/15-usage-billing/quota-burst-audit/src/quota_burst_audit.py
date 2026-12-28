"""API Over-Quota Spike & Attribution Auditor (superai-quota-burst-audit).

Pure Python 3.12 stdlib MCP plugin detecting over-quota breach episodes,
attributing excess spend across callers, routes, and retry storms, and
recommending protective burst caps.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-quota-burst-audit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_breach_episodes",
        "description": (
            "Group consecutive over-quota time buckets into breach episodes with "
            "duration, peak multiple, and excess units/cost."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "buckets": {"type": "array", "items": {"type": "object"}},
                "quota_limit": {"type": "number", "exclusiveMinimum": 0},
                "unit_cost_usd": {"type": "number", "minimum": 0, "default": 0.0},
            },
            "required": ["buckets", "quota_limit"],
        },
    },
    {
        "name": "attribute_spike_causes",
        "description": (
            "Attribute over-quota event volume to callers, routes, and retry-storm "
            "amplification inside target breach buckets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "breach_buckets": {"type": "array", "items": {"type": "string"}},
                "top_n": {"type": "integer", "minimum": 1, "default": 5},
            },
            "required": ["events"],
        },
    },
    {
        "name": "recommend_burst_caps",
        "description": (
            "Derive sustained and burst quota caps per caller (or globally) using "
            "p95/p99 consumption percentiles and headroom multipliers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "buckets": {"type": "array", "items": {"type": "object"}},
                "sustained_percentile": {"type": "number", "minimum": 0.5, "maximum": 0.99, "default": 0.9},
                "burst_headroom_multiplier": {"type": "number", "minimum": 1.0, "default": 1.25},
                "hard_ceiling": {"type": "number", "exclusiveMinimum": 0},
            },
            "required": ["buckets"],
        },
    },
    {
        "name": "generate_burst_audit_report",
        "description": (
            "Run breach detection, spike attribution, and burst-cap recommendations "
            "in one consolidated audit report."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "buckets": {"type": "array", "items": {"type": "object"}},
                "events": {"type": "array", "items": {"type": "object"}},
                "quota_limit": {"type": "number", "exclusiveMinimum": 0},
                "unit_cost_usd": {"type": "number", "minimum": 0, "default": 0.0},
            },
            "required": ["buckets", "quota_limit"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, strict_pos: bool = False) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if strict_pos and out <= 0.0:
        raise ValueError(f"Field '{name}' must be > 0.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    return out


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def detect_breach_episodes(
    buckets: list[dict[str, Any]],
    quota_limit: float,
    unit_cost_usd: float = 0.0,
) -> dict[str, Any]:
    """Identify and group consecutive over-quota buckets into breach episodes."""
    if not isinstance(buckets, list) or not buckets:
        raise ValueError("'buckets' must be a non-empty list.")
    limit = _num(quota_limit, "quota_limit", strict_pos=True)
    unit_cost = _num(unit_cost_usd, "unit_cost_usd", minimum=0.0)

    episodes: list[dict[str, Any]] = []
    breach_bucket_ids: list[str] = []
    active: dict[str, Any] | None = None
    total_excess = 0.0

    for idx, entry in enumerate(buckets):
        if not isinstance(entry, dict) or "bucket" not in entry:
            raise ValueError(f"buckets[{idx}] must include 'bucket'.")
        bid = str(entry["bucket"])
        units = _num(entry.get("units", 0.0), f"buckets[{idx}].units", minimum=0.0)

        if units > limit:
            excess = units - limit
            total_excess += excess
            breach_bucket_ids.append(bid)
            if active is None:
                active = {
                    "start_bucket": bid,
                    "end_bucket": bid,
                    "duration_buckets": 1,
                    "peak_units": units,
                    "excess_units": excess,
                }
            else:
                active["end_bucket"] = bid
                active["duration_buckets"] += 1
                active["peak_units"] = max(active["peak_units"], units)
                active["excess_units"] += excess
        elif active is not None:
            active["peak_units"] = round(active["peak_units"], 2)
            active["peak_multiple"] = round(active["peak_units"] / limit, 2)
            active["excess_units"] = round(active["excess_units"], 2)
            active["excess_cost_usd"] = round(active["excess_units"] * unit_cost, 4)
            episodes.append(active)
            active = None

    if active is not None:
        active["peak_units"] = round(active["peak_units"], 2)
        active["peak_multiple"] = round(active["peak_units"] / limit, 2)
        active["excess_units"] = round(active["excess_units"], 2)
        active["excess_cost_usd"] = round(active["excess_units"] * unit_cost, 4)
        episodes.append(active)

    return {
        "plugin_id": PLUGIN_ID,
        "quota_limit": limit,
        "buckets_checked": len(buckets),
        "breach_bucket_count": len(breach_bucket_ids),
        "episode_count": len(episodes),
        "total_excess_units": round(total_excess, 2),
        "total_excess_cost_usd": round(total_excess * unit_cost, 4),
        "breach_buckets": breach_bucket_ids,
        "episodes": episodes,
    }


def attribute_spike_causes(
    events: list[dict[str, Any]],
    breach_buckets: list[str] | None = None,
    top_n: int = 5,
) -> dict[str, Any]:
    """Attribute consumption inside breach windows to callers, routes, and retries."""
    if not isinstance(events, list) or not events:
        raise ValueError("'events' must be a non-empty list.")
    filter_set = set(str(b) for b in breach_buckets) if breach_buckets else None

    caller_units: dict[str, float] = {}
    route_units: dict[str, float] = {}
    total_units = 0.0
    retry_units = 0.0
    matched_events = 0

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object.")
        if filter_set is not None and str(ev.get("bucket", "")) not in filter_set:
            continue
        matched_events += 1
        units = _num(ev.get("units", 1.0), f"events[{idx}].units", minimum=0.0)
        caller = str(ev.get("caller", "unknown"))
        route = str(ev.get("route", "default"))
        is_retry = bool(ev.get("is_retry", False))

        total_units += units
        if is_retry:
            retry_units += units
        caller_units[caller] = caller_units.get(caller, 0.0) + units
        route_units[route] = route_units.get(route, 0.0) + units

    def _rank(mapping: dict[str, float], key_name: str) -> list[dict[str, Any]]:
        ordered = sorted(mapping.items(), key=lambda kv: kv[1], reverse=True)[: max(1, int(top_n))]
        return [
            {
                key_name: k,
                "units": round(v, 2),
                "share_pct": round((v / total_units * 100.0), 2) if total_units > 0 else 0.0,
            }
            for k, v in ordered
        ]

    retry_share = (retry_units / total_units * 100.0) if total_units > 0 else 0.0
    retry_storm = retry_share >= 20.0
    top_callers = _rank(caller_units, "caller")
    top_routes = _rank(route_units, "route")

    return {
        "plugin_id": PLUGIN_ID,
        "matched_events": matched_events,
        "total_units": round(total_units, 2),
        "retry_units": round(retry_units, 2),
        "retry_share_pct": round(retry_share, 2),
        "retry_storm_detected": retry_storm,
        "top_callers": top_callers,
        "top_routes": top_routes,
    }


def recommend_burst_caps(
    buckets: list[dict[str, Any]],
    sustained_percentile: float = 0.9,
    burst_headroom_multiplier: float = 1.25,
    hard_ceiling: float | None = None,
) -> dict[str, Any]:
    """Recommend sustained and burst quota caps from historical buckets."""
    if not isinstance(buckets, list) or not buckets:
        raise ValueError("'buckets' must be a non-empty list.")
    s_pct = _num(sustained_percentile, "sustained_percentile", minimum=0.5)
    if s_pct > 0.99:
        raise ValueError("'sustained_percentile' must be <= 0.99.")
    mult = _num(burst_headroom_multiplier, "burst_headroom_multiplier", minimum=1.0)

    vals = [_num(b.get("units", 0.0), "units", minimum=0.0) for b in buckets]
    p50 = _percentile(vals, 0.50)
    sustained = _percentile(vals, s_pct)
    p99 = _percentile(vals, 0.99)
    burst = p99 * mult
    if hard_ceiling is not None:
        ceiling = _num(hard_ceiling, "hard_ceiling", strict_pos=True)
        burst = min(burst, ceiling)
        sustained = min(sustained, burst)

    return {
        "plugin_id": PLUGIN_ID,
        "buckets_sampled": len(vals),
        "median_units": round(p50, 2),
        "p99_units": round(p99, 2),
        "recommended_sustained_cap": round(sustained, 2),
        "recommended_burst_cap": round(burst, 2),
        "burst_to_sustained_ratio": round(burst / sustained, 2) if sustained > 0 else 1.0,
    }


def generate_burst_audit_report(
    buckets: list[dict[str, Any]],
    quota_limit: float,
    events: list[dict[str, Any]] | None = None,
    unit_cost_usd: float = 0.0,
) -> dict[str, Any]:
    """Generate a unified burst breach, attribution, and cap-sizing report."""
    episodes = detect_breach_episodes(buckets, quota_limit=quota_limit, unit_cost_usd=unit_cost_usd)
    attribution = (
        attribute_spike_causes(events, breach_buckets=episodes["breach_buckets"])
        if events
        else None
    )
    caps = recommend_burst_caps(buckets)

    actions: list[str] = []
    if episodes["episode_count"] > 0:
        actions.append(
            f"Detected {episodes['episode_count']} breach episode(s) totaling {episodes['total_excess_units']:.1f} excess units."
        )
    if attribution and attribution["retry_storm_detected"]:
        actions.append("Retry storm detected (>20% retry share); add exponential backoff and jitter.")
    if attribution and attribution["top_callers"]:
        top = attribution["top_callers"][0]
        actions.append(f"Enforce per-caller limit on '{top['caller']}' ({top['share_pct']:.1f}% of breach volume).")
    if not actions:
        actions.append("Traffic stayed within configured quota limits.")

    return {
        "plugin_id": PLUGIN_ID,
        "breaches": episodes,
        "attribution": attribution,
        "recommended_caps": caps,
        "actions": actions,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "detect_breach_episodes":
        return detect_breach_episodes(
            buckets=args.get("buckets", []),
            quota_limit=args.get("quota_limit", 0),
            unit_cost_usd=float(args.get("unit_cost_usd", 0.0)),
        )
    if name == "attribute_spike_causes":
        return attribute_spike_causes(
            events=args.get("events", []),
            breach_buckets=args.get("breach_buckets"),
            top_n=int(args.get("top_n", 5)),
        )
    if name == "recommend_burst_caps":
        return recommend_burst_caps(
            buckets=args.get("buckets", []),
            sustained_percentile=float(args.get("sustained_percentile", 0.9)),
            burst_headroom_multiplier=float(args.get("burst_headroom_multiplier", 1.25)),
            hard_ceiling=args.get("hard_ceiling"),
        )
    if name == "generate_burst_audit_report":
        return generate_burst_audit_report(
            buckets=args.get("buckets", []),
            quota_limit=args.get("quota_limit", 0),
            events=args.get("events"),
            unit_cost_usd=float(args.get("unit_cost_usd", 0.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="API Over-Quota Spike & Attribution Auditor CLI")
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
