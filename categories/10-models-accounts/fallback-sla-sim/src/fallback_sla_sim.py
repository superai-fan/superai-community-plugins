"""Pure-stdlib analytical multi-provider LLM availability and failover calculator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-fallback-sla-sim"

_MINUTES_PER_MONTH = 30.0 * 24.0 * 60.0
_MINUTES_PER_YEAR = 365.0 * 24.0 * 60.0

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_availability",
        "description": "Compute series or parallel availability, nines, and downtime minutes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "availabilities": {"type": "array", "items": {"type": "number"}},
                "topology": {"type": "string", "enum": ["parallel", "series"]},
            },
            "required": ["availabilities"],
        },
    },
    {
        "name": "analyze_failover_chain",
        "description": "Compute composite availability, expected/worst latency, and cost-under-failover for a chain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "providers": {"type": "array", "items": {"type": "object"}},
                "failover_overhead_ms": {"type": "number"},
                "correlated_failure_prob": {"type": "number"},
            },
            "required": ["providers"],
        },
    },
    {
        "name": "calc_rate_spillover",
        "description": "Calculate RPM spillover and dropped traffic ratio across ordered provider capacities.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "demand_rpm": {"type": "number"},
                "providers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["demand_rpm", "providers"],
        },
    },
    {
        "name": "optimize_traffic_split",
        "description": "Find optimal primary/secondary traffic split meeting a target availability SLA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "primary": {"type": "object"},
                "secondary": {"type": "object"},
                "step_pct": {"type": "integer"},
                "objective": {"type": "string", "enum": ["cost", "latency"]},
                "min_availability": {"type": "number"},
            },
            "required": ["primary", "secondary"],
        },
    },
]


def _validate_prob(val: float, name: str) -> float:
    p = float(val)
    if not (0.0 <= p <= 1.0):
        raise ValueError(f"{name} must be within [0.0, 1.0]")
    return p


def _nines(availability: float) -> float:
    unavail = 1.0 - availability
    if unavail <= 0.0:
        return 9.0
    return round(-math.log10(unavail), 2)


def calc_availability(availabilities: list[float], topology: str = "parallel") -> dict[str, Any]:
    """Compute analytical series or parallel availability and downtime budgets."""
    if not isinstance(availabilities, list) or not availabilities:
        raise ValueError("availabilities must be a non-empty list")
    if topology not in ("parallel", "series"):
        raise ValueError("topology must be 'parallel' or 'series'")
    probs = [_validate_prob(a, "availability") for a in availabilities]

    if topology == "parallel":
        unavail = 1.0
        for p in probs:
            unavail *= (1.0 - p)
        composite = 1.0 - unavail
    else:
        composite = 1.0
        for p in probs:
            composite *= p

    return {
        "topology": topology,
        "component_count": len(probs),
        "composite_availability": round(composite, 8),
        "nines": _nines(composite),
        "downtime_minutes_per_month": round((1.0 - composite) * _MINUTES_PER_MONTH, 3),
        "downtime_minutes_per_year": round((1.0 - composite) * _MINUTES_PER_YEAR, 3),
    }


def analyze_failover_chain(
    providers: list[dict[str, Any]],
    failover_overhead_ms: float = 120.0,
    correlated_failure_prob: float = 0.0,
) -> dict[str, Any]:
    """Compute composite availability, expected/tail latency, and blended cost for a failover chain."""
    if not isinstance(providers, list) or not providers:
        raise ValueError("providers must be a non-empty list of objects")
    if failover_overhead_ms < 0:
        raise ValueError("failover_overhead_ms must be >= 0")
    corr = _validate_prob(correlated_failure_prob, "correlated_failure_prob")

    reach_prob = 1.0
    expected_latency = 0.0
    expected_cost = 0.0
    worst_case_latency = 0.0
    hop_breakdown: list[dict[str, Any]] = []
    success_prob_indep = 0.0

    for idx, raw in enumerate(providers):
        if not isinstance(raw, dict):
            raise ValueError(f"provider[{idx}] must be an object")
        pid = str(raw.get("id", f"p-{idx}"))
        avail = _validate_prob(raw.get("availability", 0.99), f"{pid}.availability")
        lat = max(0.0, float(raw.get("latency_ms", 500.0)))
        cost = max(0.0, float(raw.get("cost_per_1k", 0.0)))
        timeout_ms = max(lat, float(raw.get("timeout_ms", lat + failover_overhead_ms)))

        p_success_here = reach_prob * avail
        p_fail_here = reach_prob * (1.0 - avail)
        cum_lat = worst_case_latency + lat
        expected_latency += p_success_here * cum_lat
        expected_cost += reach_prob * cost
        if idx > 0:
            worst_case_latency += timeout_ms
        else:
            worst_case_latency = lat if len(providers) == 1 else timeout_ms
        success_prob_indep += p_success_here

        hop_breakdown.append({
            "hop": idx,
            "provider_id": pid,
            "traffic_share_pct": round(reach_prob * 100.0, 4),
            "success_share_pct": round(p_success_here * 100.0, 4),
            "expected_hop_cost_per_1k": round(reach_prob * cost, 6),
        })
        reach_prob = p_fail_here

    # Incorporate optional common-mode correlated outage floor.
    composite = success_prob_indep * (1.0 - corr)
    if success_prob_indep > 0:
        expected_latency = expected_latency / success_prob_indep
    drop_prob = 1.0 - composite

    return {
        "provider_count": len(providers),
        "composite_availability": round(composite, 8),
        "composite_nines": _nines(composite),
        "drop_rate_pct": round(drop_prob * 100.0, 4),
        "downtime_minutes_per_month": round(drop_prob * _MINUTES_PER_MONTH, 3),
        "expected_latency_ms": round(expected_latency, 2),
        "worst_case_latency_ms": round(worst_case_latency, 2),
        "blended_cost_per_1k": round(expected_cost, 6),
        "hops": hop_breakdown,
    }


def calc_rate_spillover(demand_rpm: float, providers: list[dict[str, Any]]) -> dict[str, Any]:
    """Model sequential RPM demand spillover across provider capacities."""
    demand = float(demand_rpm)
    if demand < 0:
        raise ValueError("demand_rpm must be >= 0")
    if not isinstance(providers, list) or not providers:
        raise ValueError("providers must be a non-empty list of objects")

    remaining = demand
    total_served = 0.0
    total_cost = 0.0
    allocations: list[dict[str, Any]] = []

    for idx, raw in enumerate(providers):
        if not isinstance(raw, dict):
            raise ValueError(f"provider[{idx}] must be an object")
        pid = str(raw.get("id", f"p-{idx}"))
        cap = max(0.0, float(raw.get("capacity_rpm", 0.0)))
        cost = max(0.0, float(raw.get("cost_per_1k", 0.0)))
        served = min(remaining, cap)
        remaining -= served
        total_served += served
        total_cost += (served / 1000.0) * cost
        allocations.append({
            "provider_id": pid,
            "capacity_rpm": cap,
            "served_rpm": round(served, 2),
            "utilization_pct": round((served / cap * 100.0) if cap > 0 else 0.0, 2),
            "spillover_out_rpm": round(remaining, 2),
        })

    dropped = remaining
    drop_pct = (dropped / demand * 100.0) if demand > 0 else 0.0
    return {
        "demand_rpm": demand,
        "served_rpm": round(total_served, 2),
        "dropped_rpm": round(dropped, 2),
        "drop_ratio_pct": round(drop_pct, 2),
        "cost_per_minute_usd": round(total_cost, 6),
        "allocations": allocations,
    }


def optimize_traffic_split(
    primary: dict[str, Any],
    secondary: dict[str, Any],
    step_pct: int = 5,
    objective: str = "cost",
    min_availability: float = 0.99,
) -> dict[str, Any]:
    """Search discrete primary/secondary active-active splits meeting min_availability."""
    if not isinstance(primary, dict) or not isinstance(secondary, dict):
        raise ValueError("primary and secondary must be objects")
    if step_pct < 1 or step_pct > 50:
        raise ValueError("step_pct must be between 1 and 50")
    if objective not in ("cost", "latency"):
        raise ValueError("objective must be 'cost' or 'latency'")
    min_avail = _validate_prob(min_availability, "min_availability")

    a1 = _validate_prob(primary.get("availability", 0.99), "primary.availability")
    a2 = _validate_prob(secondary.get("availability", 0.99), "secondary.availability")
    c1 = max(0.0, float(primary.get("cost_per_1k", 0.0)))
    c2 = max(0.0, float(secondary.get("cost_per_1k", 0.0)))
    l1 = max(0.0, float(primary.get("latency_ms", 500.0)))
    l2 = max(0.0, float(secondary.get("latency_ms", 500.0)))

    candidates: list[dict[str, Any]] = []
    pct = 0
    while pct <= 100:
        w1 = pct / 100.0
        w2 = 1.0 - w1
        blended_avail = w1 * a1 + w2 * a2
        blended_cost = w1 * c1 + w2 * c2
        blended_lat = w1 * l1 + w2 * l2
        if blended_avail >= min_avail - 1e-12:
            candidates.append({
                "primary_pct": pct,
                "secondary_pct": 100 - pct,
                "blended_availability": round(blended_avail, 6),
                "blended_cost_per_1k": round(blended_cost, 6),
                "blended_latency_ms": round(blended_lat, 2),
            })
        pct += step_pct

    if not candidates:
        return {"feasible": False, "min_availability": min_avail, "best": None, "evaluated": 0}

    key_field = "blended_cost_per_1k" if objective == "cost" else "blended_latency_ms"
    best = min(candidates, key=lambda item: (item[key_field], -item["blended_availability"]))
    return {
        "feasible": True,
        "objective": objective,
        "min_availability": min_avail,
        "best": best,
        "feasible_count": len(candidates),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "calc_availability":
            result = calc_availability(args["availabilities"], topology=str(args.get("topology", "parallel")))
        elif tool_name == "analyze_failover_chain":
            result = analyze_failover_chain(
                providers=args["providers"],
                failover_overhead_ms=float(args.get("failover_overhead_ms", 120.0)),
                correlated_failure_prob=float(args.get("correlated_failure_prob", 0.0)),
            )
        elif tool_name == "calc_rate_spillover":
            result = calc_rate_spillover(demand_rpm=float(args["demand_rpm"]), providers=args["providers"])
        elif tool_name == "optimize_traffic_split":
            result = optimize_traffic_split(
                primary=args["primary"],
                secondary=args["secondary"],
                step_pct=int(args.get("step_pct", 5)),
                objective=str(args.get("objective", "cost")),
                min_availability=float(args.get("min_availability", 0.99)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-provider LLM failover SLA calculator")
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
