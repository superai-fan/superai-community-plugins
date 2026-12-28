"""Multi-Model Cascade & Confidence Routing Lab (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-llm-routing-econ"


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_pct(value: Any, field: str) -> float:
    num = _require_non_negative(value, field)
    if num > 100.0:
        raise ValueError(f"{field} must be between 0 and 100")
    return num


def _parse_tiers(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("tiers must be a non-empty list")
    parsed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"tiers[{idx}] must be an object")
        name = str(entry.get("name", f"tier-{idx}")).strip() or f"tier-{idx}"
        if name in seen:
            raise ValueError(f"Duplicate tier name: {name}")
        seen.add(name)
        cost = _require_non_negative(entry.get("cost_per_call_usd", 0.0), f"tiers[{idx}].cost_per_call_usd")
        accept = _require_pct(entry.get("accept_rate_pct", 100.0), f"tiers[{idx}].accept_rate_pct")
        lat = _require_non_negative(entry.get("latency_ms", 0.0), f"tiers[{idx}].latency_ms")
        parsed.append({"name": name, "cost_per_call_usd": cost, "accept_rate_pct": accept, "latency_ms": lat})
    return parsed


def evaluate_cascade_cost(
    monthly_requests: float,
    tiers: list[dict[str, Any]],
    router_cost_per_call_usd: float = 0.0,
    router_latency_ms: float = 0.0,
) -> dict[str, Any]:
    """Compute cascade routing spend, double-pay escalation waste, and expected latency."""
    reqs = _require_non_negative(monthly_requests, "monthly_requests")
    parsed = _parse_tiers(tiers)
    r_cost = _require_non_negative(router_cost_per_call_usd, "router_cost_per_call_usd")
    r_lat = _require_non_negative(router_latency_ms, "router_latency_ms")

    baseline_unit = parsed[-1]["cost_per_call_usd"]
    baseline_lat = parsed[-1]["latency_ms"]
    remaining_frac = 1.0
    exp_cost = r_cost
    exp_lat = r_lat
    double_pay_waste = 0.0
    breakdown: list[dict[str, Any]] = []

    for idx, tier in enumerate(parsed):
        is_last = idx == len(parsed) - 1
        accept_frac = 1.0 if is_last else (tier["accept_rate_pct"] / 100.0)
        traffic_entering = remaining_frac
        accepted = traffic_entering * accept_frac
        escalated = traffic_entering - accepted
        tier_cost = traffic_entering * tier["cost_per_call_usd"]
        tier_lat = traffic_entering * tier["latency_ms"]
        exp_cost += tier_cost
        exp_lat += tier_lat
        if not is_last:
            double_pay_waste += escalated * tier["cost_per_call_usd"]
        breakdown.append(
            {
                "tier": tier["name"],
                "traffic_entering_pct": round(traffic_entering * 100.0, 2),
                "accepted_share_pct": round(accepted * 100.0, 2),
                "escalated_share_pct": round(escalated * 100.0, 2),
                "monthly_cost_usd": round(reqs * tier_cost, 2),
            }
        )
        remaining_frac = escalated

    baseline_m = reqs * baseline_unit
    cascade_m = reqs * exp_cost
    savings_m = baseline_m - cascade_m
    savings_pct = round((savings_m / baseline_m) * 100.0, 2) if baseline_m > 0.0 else 0.0
    waste_m = reqs * double_pay_waste

    return {
        "plugin_id": PLUGIN_ID,
        "monthly_requests": round(reqs),
        "baseline_flagship_monthly_usd": round(baseline_m, 2),
        "cascade_monthly_usd": round(cascade_m, 2),
        "monthly_savings_usd": round(savings_m, 2),
        "savings_pct": savings_pct,
        "double_pay_escalation_waste_usd": round(waste_m, 2),
        "router_monthly_cost_usd": round(reqs * r_cost, 2),
        "expected_cost_per_call_usd": round(exp_cost, 6),
        "expected_latency_ms": round(exp_lat, 1),
        "latency_delta_vs_flagship_ms": round(exp_lat - baseline_lat, 1),
        "profitable": savings_m > 0.0,
        "tiers": breakdown,
    }


def find_min_acceptance_rate(
    cheap_cost_per_call_usd: float,
    flagship_cost_per_call_usd: float,
    router_cost_per_call_usd: float = 0.0,
) -> dict[str, Any]:
    """Solve minimum tier-1 acceptance rate for a 2-tier cascade to beat flagship."""
    c_cheap = _require_non_negative(cheap_cost_per_call_usd, "cheap_cost_per_call_usd")
    c_flag = _require_non_negative(flagship_cost_per_call_usd, "flagship_cost_per_call_usd")
    c_router = _require_non_negative(router_cost_per_call_usd, "router_cost_per_call_usd")

    # c_router + c_cheap + (1 - a) * c_flag < c_flag  =>  a > (c_router + c_cheap) / c_flag
    if c_flag <= 0.0:
        return {
            "plugin_id": PLUGIN_ID,
            "feasible": False,
            "breakeven_accept_rate_pct": None,
            "cost_ratio": 0.0,
        }
    needed = (c_router + c_cheap) / c_flag
    feasible = needed <= 1.0
    return {
        "plugin_id": PLUGIN_ID,
        "feasible": feasible,
        "cost_ratio": round(c_cheap / c_flag, 4),
        "breakeven_accept_rate_pct": round(needed * 100.0, 2) if feasible else None,
        "overhead_per_miss_usd": round(c_router + c_cheap, 6),
    }


def sweep_confidence_thresholds(
    monthly_requests: float,
    cheap_cost_per_call_usd: float,
    flagship_cost_per_call_usd: float,
    cheap_latency_ms: float = 220.0,
    flagship_latency_ms: float = 1400.0,
    accept_rates_pct: list[float] | None = None,
    router_cost_per_call_usd: float = 0.0,
) -> dict[str, Any]:
    """Sweep tier-1 acceptance rates to show savings, waste, and latency curves."""
    if accept_rates_pct is None:
        rates = [20.0, 40.0, 60.0, 75.0, 85.0, 95.0]
    else:
        if not isinstance(rates := accept_rates_pct, list) or not rates:
            raise ValueError("accept_rates_pct must be a non-empty list")
        rates = [_require_pct(r, "accept_rates_pct[]") for r in rates]

    rows: list[dict[str, Any]] = []
    for rate in sorted(rates):
        res = evaluate_cascade_cost(
            monthly_requests=monthly_requests,
            tiers=[
                {"name": "tier1", "cost_per_call_usd": cheap_cost_per_call_usd, "accept_rate_pct": rate, "latency_ms": cheap_latency_ms},
                {"name": "flagship", "cost_per_call_usd": flagship_cost_per_call_usd, "accept_rate_pct": 100.0, "latency_ms": flagship_latency_ms},
            ],
            router_cost_per_call_usd=router_cost_per_call_usd,
        )
        rows.append(
            {
                "accept_rate_pct": rate,
                "cascade_monthly_usd": res["cascade_monthly_usd"],
                "monthly_savings_usd": res["monthly_savings_usd"],
                "savings_pct": res["savings_pct"],
                "double_pay_waste_usd": res["double_pay_escalation_waste_usd"],
                "expected_latency_ms": res["expected_latency_ms"],
                "profitable": res["profitable"],
            }
        )
    return {
        "plugin_id": PLUGIN_ID,
        "points_tested": len(rows),
        "curve": rows,
    }


def compare_routing_topologies(
    monthly_requests: float,
    flash_cost_usd: float = 0.0015,
    standard_cost_usd: float = 0.008,
    flagship_cost_usd: float = 0.03,
    flash_accept_pct: float = 50.0,
    standard_accept_pct: float = 65.0,
    flash_latency_ms: float = 200.0,
    standard_latency_ms: float = 650.0,
    flagship_latency_ms: float = 1500.0,
) -> dict[str, Any]:
    """Compare all-flagship, 2-tier cascade, and 3-tier cascade topologies."""
    direct = evaluate_cascade_cost(
        monthly_requests,
        [{"name": "flagship", "cost_per_call_usd": flagship_cost_usd, "accept_rate_pct": 100.0, "latency_ms": flagship_latency_ms}],
    )
    two_tier = evaluate_cascade_cost(
        monthly_requests,
        [
            {"name": "flash", "cost_per_call_usd": flash_cost_usd, "accept_rate_pct": flash_accept_pct, "latency_ms": flash_latency_ms},
            {"name": "flagship", "cost_per_call_usd": flagship_cost_usd, "accept_rate_pct": 100.0, "latency_ms": flagship_latency_ms},
        ],
    )
    three_tier = evaluate_cascade_cost(
        monthly_requests,
        [
            {"name": "flash", "cost_per_call_usd": flash_cost_usd, "accept_rate_pct": flash_accept_pct, "latency_ms": flash_latency_ms},
            {"name": "standard", "cost_per_call_usd": standard_cost_usd, "accept_rate_pct": standard_accept_pct, "latency_ms": standard_latency_ms},
            {"name": "flagship", "cost_per_call_usd": flagship_cost_usd, "accept_rate_pct": 100.0, "latency_ms": flagship_latency_ms},
        ],
    )
    options = [
        {"topology": "all_flagship", "monthly_usd": direct["cascade_monthly_usd"], "savings_pct": 0.0, "expected_latency_ms": direct["expected_latency_ms"]},
        {"topology": "two_tier_cascade", "monthly_usd": two_tier["cascade_monthly_usd"], "savings_pct": two_tier["savings_pct"], "expected_latency_ms": two_tier["expected_latency_ms"]},
        {"topology": "three_tier_cascade", "monthly_usd": three_tier["cascade_monthly_usd"], "savings_pct": three_tier["savings_pct"], "expected_latency_ms": three_tier["expected_latency_ms"]},
    ]
    winner = min(options, key=lambda o: o["monthly_usd"])["topology"]
    return {
        "plugin_id": PLUGIN_ID,
        "recommended_topology": winner,
        "topologies": options,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_cascade_cost",
        "description": "Compute multi-tier cascade monthly cost, double-pay waste, and latency.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_requests", "tiers"],
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "tiers": {"type": "array", "minItems": 1},
                "router_cost_per_call_usd": {"type": "number", "default": 0.0},
                "router_latency_ms": {"type": "number", "default": 0.0},
            },
        },
    },
    {
        "name": "find_min_acceptance_rate",
        "description": "Solve break-even tier-1 acceptance rate for a 2-tier cascade vs flagship.",
        "inputSchema": {
            "type": "object",
            "required": ["cheap_cost_per_call_usd", "flagship_cost_per_call_usd"],
            "properties": {
                "cheap_cost_per_call_usd": {"type": "number", "minimum": 0},
                "flagship_cost_per_call_usd": {"type": "number", "minimum": 0},
                "router_cost_per_call_usd": {"type": "number", "default": 0.0},
            },
        },
    },
    {
        "name": "sweep_confidence_thresholds",
        "description": "Sweep acceptance rates showing savings, escalation waste, and latency.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_requests", "cheap_cost_per_call_usd", "flagship_cost_per_call_usd"],
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "cheap_cost_per_call_usd": {"type": "number", "minimum": 0},
                "flagship_cost_per_call_usd": {"type": "number", "minimum": 0},
                "accept_rates_pct": {"type": "array", "items": {"type": "number"}},
            },
        },
    },
    {
        "name": "compare_routing_topologies",
        "description": "Compare all-flagship, 2-tier cascade, and 3-tier cascade costs and latencies.",
        "inputSchema": {
            "type": "object",
            "required": ["monthly_requests"],
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "flash_accept_pct": {"type": "number", "default": 50.0},
                "standard_accept_pct": {"type": "number", "default": 65.0},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the cascade routing economics lab."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "evaluate_cascade_cost":
        return evaluate_cascade_cost(**args)
    if name == "find_min_acceptance_rate":
        return find_min_acceptance_rate(**args)
    if name == "sweep_confidence_thresholds":
        return sweep_confidence_thresholds(**args)
    if name == "compare_routing_topologies":
        return compare_routing_topologies(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Multi-Model Cascade & Confidence Routing Lab")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
