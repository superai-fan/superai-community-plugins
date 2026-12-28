"""Inference Batch & Replica Autoscaling Modeler (superai-gpu-cluster-sched).

Pure Python 3.12 stdlib MCP plugin modeling dynamic-batching throughput, queue
p95 latency, replica autoscaling schedules, and GPU fleet cost comparisons.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-gpu-cluster-sched"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "model_dynamic_batching",
        "description": (
            "Sweep dynamic batch sizes to evaluate throughput (req/s), service "
            "latency, p95 wait, and the optimal batch size meeting an SLA deadline."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_latency_ms": {"type": "number", "exclusiveMinimum": 0},
                "per_item_latency_ms": {"type": "number", "minimum": 0},
                "max_batch_size": {"type": "integer", "minimum": 1, "maximum": 128, "default": 16},
                "batch_wait_timeout_ms": {"type": "number", "minimum": 0, "default": 40},
                "sla_p95_ms": {"type": "number", "exclusiveMinimum": 0, "default": 800},
            },
            "required": ["base_latency_ms", "per_item_latency_ms"],
        },
    },
    {
        "name": "size_replica_count",
        "description": (
            "Compute minimum GPU replica count for target RPS under utilization "
            "and p95 queue-latency budgets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_rps": {"type": "number", "minimum": 0},
                "replica_throughput_rps": {"type": "number", "exclusiveMinimum": 0},
                "service_latency_ms": {"type": "number", "exclusiveMinimum": 0, "default": 200},
                "max_utilization": {"type": "number", "exclusiveMinimum": 0, "maximum": 0.98, "default": 0.75},
                "min_replicas": {"type": "integer", "minimum": 1, "default": 1},
                "warm_spare": {"type": "integer", "minimum": 0, "default": 0},
                "hourly_cost_per_replica_usd": {"type": "number", "minimum": 0, "default": 3.2},
            },
            "required": ["target_rps", "replica_throughput_rps"],
        },
    },
    {
        "name": "simulate_autoscale_curve",
        "description": (
            "Simulate hourly replica autoscaling over a traffic RPS curve and "
            "compare fleet cost against static peak provisioning."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "hourly_rps": {"type": "array", "items": {"type": "number"}},
                "replica_throughput_rps": {"type": "number", "exclusiveMinimum": 0},
                "hourly_cost_per_replica_usd": {"type": "number", "minimum": 0, "default": 3.2},
                "max_utilization": {"type": "number", "exclusiveMinimum": 0, "maximum": 0.98, "default": 0.75},
                "min_replicas": {"type": "integer", "minimum": 1, "default": 1},
                "max_replicas": {"type": "integer", "minimum": 1, "default": 64},
                "scale_down_step_cap": {"type": "integer", "minimum": 1, "default": 4},
            },
            "required": ["hourly_rps", "replica_throughput_rps"],
        },
    },
    {
        "name": "estimate_fleet_cost",
        "description": (
            "Estimate daily, monthly, and annual GPU fleet costs across on-demand, "
            "reserved, and spot instance mixes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "avg_replicas": {"type": "number", "minimum": 0},
                "on_demand_hourly_usd": {"type": "number", "minimum": 0},
                "reserved_share": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.4},
                "reserved_discount_pct": {"type": "number", "minimum": 0, "maximum": 80, "default": 35.0},
                "spot_share": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.2},
                "spot_discount_pct": {"type": "number", "minimum": 0, "maximum": 90, "default": 60.0},
                "hours_per_month": {"type": "number", "minimum": 1, "maximum": 744, "default": 730},
            },
            "required": ["avg_replicas", "on_demand_hourly_usd"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None, strict_pos: bool = False) -> float:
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
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def model_dynamic_batching(
    base_latency_ms: float,
    per_item_latency_ms: float,
    max_batch_size: int = 16,
    batch_wait_timeout_ms: float = 40.0,
    sla_p95_ms: float = 800.0,
) -> dict[str, Any]:
    """Evaluate throughput and latency across candidate dynamic batch sizes."""
    base_ms = _num(base_latency_ms, "base_latency_ms", strict_pos=True)
    item_ms = _num(per_item_latency_ms, "per_item_latency_ms", minimum=0.0)
    wait_ms = _num(batch_wait_timeout_ms, "batch_wait_timeout_ms", minimum=0.0)
    sla_ms = _num(sla_p95_ms, "sla_p95_ms", strict_pos=True)
    max_b = int(_num(max_batch_size, "max_batch_size", minimum=1, maximum=128))

    sweep: list[dict[str, Any]] = []
    candidates = sorted({1, 2, 4, 8, 12, 16, 24, 32, 48, 64, 96, 128, max_b})
    candidates = [b for b in candidates if b <= max_b]

    best_compliant: dict[str, Any] | None = None
    for b in candidates:
        service_ms = base_ms + b * item_ms
        # Effective p95 includes batch formation wait + mild queueing factor.
        avg_wait = 0.0 if b == 1 else min(wait_ms, service_ms * 0.25)
        p95_ms = service_ms * 1.18 + avg_wait * 1.6
        throughput_rps = (b / (service_ms / 1000.0))
        meets_sla = p95_ms <= sla_ms
        row = {
            "batch_size": b,
            "service_latency_ms": round(service_ms, 2),
            "est_p95_latency_ms": round(p95_ms, 2),
            "throughput_rps": round(throughput_rps, 2),
            "meets_sla": meets_sla,
        }
        sweep.append(row)
        if meets_sla and (best_compliant is None or throughput_rps > best_compliant["throughput_rps"]):
            best_compliant = row

    return {
        "plugin_id": PLUGIN_ID,
        "sla_p95_ms": sla_ms,
        "recommended_batch_size": best_compliant["batch_size"] if best_compliant else 1,
        "recommended_throughput_rps": best_compliant["throughput_rps"] if best_compliant else sweep[0]["throughput_rps"],
        "sla_feasible": best_compliant is not None,
        "sweep": sweep,
    }


def size_replica_count(
    target_rps: float,
    replica_throughput_rps: float,
    service_latency_ms: float = 200.0,
    max_utilization: float = 0.75,
    min_replicas: int = 1,
    warm_spare: int = 0,
    hourly_cost_per_replica_usd: float = 3.2,
) -> dict[str, Any]:
    """Calculate minimum GPU replicas needed to serve target_rps safely."""
    rps = _num(target_rps, "target_rps", minimum=0.0)
    cap_per_rep = _num(replica_throughput_rps, "replica_throughput_rps", strict_pos=True)
    svc_ms = _num(service_latency_ms, "service_latency_ms", strict_pos=True)
    max_util = _num(max_utilization, "max_utilization", minimum=0.05, maximum=0.98)
    min_rep = int(_num(min_replicas, "min_replicas", minimum=1))
    spare = int(_num(warm_spare, "warm_spare", minimum=0))
    hourly_cost = _num(hourly_cost_per_replica_usd, "hourly_cost_per_replica_usd", minimum=0.0)

    safe_cap = cap_per_rep * max_util
    needed = math.ceil(rps / safe_cap) if rps > 0 else 0
    total_replicas = max(min_rep, needed + spare)
    actual_util = (rps / (total_replicas * cap_per_rep)) if total_replicas > 0 else 0.0
    # M/M/1-inspired queueing approximation per replica for indicative p95 latency.
    rho = min(0.97, actual_util)
    queue_factor = 1.0 / (1.0 - rho) if rho > 0 else 1.0
    est_p95_ms = svc_ms * (1.0 + 0.65 * (queue_factor - 1.0))

    return {
        "plugin_id": PLUGIN_ID,
        "target_rps": round(rps, 2),
        "replicas_required": total_replicas,
        "active_utilization_pct": round(actual_util * 100.0, 2),
        "aggregate_capacity_rps": round(total_replicas * cap_per_rep, 2),
        "est_p95_latency_ms": round(est_p95_ms, 2),
        "hourly_fleet_cost_usd": round(total_replicas * hourly_cost, 4),
    }


def simulate_autoscale_curve(
    hourly_rps: list[float],
    replica_throughput_rps: float,
    hourly_cost_per_replica_usd: float = 3.2,
    max_utilization: float = 0.75,
    min_replicas: int = 1,
    max_replicas: int = 64,
    scale_down_step_cap: int = 4,
) -> dict[str, Any]:
    """Simulate hourly autoscaling vs static peak provisioning."""
    if not isinstance(hourly_rps, list) or not hourly_rps:
        raise ValueError("'hourly_rps' must be a non-empty list.")
    cap_per_rep = _num(replica_throughput_rps, "replica_throughput_rps", strict_pos=True)
    hourly_cost = _num(hourly_cost_per_replica_usd, "hourly_cost_per_replica_usd", minimum=0.0)
    max_util = _num(max_utilization, "max_utilization", minimum=0.05, maximum=0.98)
    min_rep = int(_num(min_replicas, "min_replicas", minimum=1))
    max_rep = int(_num(max_replicas, "max_replicas", minimum=min_rep))
    down_cap = int(_num(scale_down_step_cap, "scale_down_step_cap", minimum=1))

    peak_rps = max(_num(v, "hourly_rps", minimum=0.0) for v in hourly_rps)
    static_replicas = min(max_rep, max(min_rep, math.ceil(peak_rps / (cap_per_rep * max_util)) if peak_rps > 0 else min_rep))
    static_gpu_hours = static_replicas * len(hourly_rps)

    current = min_rep
    schedule: list[dict[str, Any]] = []
    auto_gpu_hours = 0
    overloaded_hours = 0

    for hour, raw in enumerate(hourly_rps):
        rps = _num(raw, f"hourly_rps[{hour}]", minimum=0.0)
        desired = math.ceil(rps / (cap_per_rep * max_util)) if rps > 0 else min_rep
        desired = max(min_rep, min(max_rep, desired))
        if desired >= current:
            current = desired
        else:
            current = max(desired, current - down_cap)
        auto_gpu_hours += current
        util = (rps / (current * cap_per_rep)) if current > 0 else 0.0
        if util > 1.0:
            overloaded_hours += 1
        schedule.append(
            {
                "hour": hour,
                "rps": round(rps, 2),
                "desired_replicas": desired,
                "active_replicas": current,
                "utilization_pct": round(util * 100.0, 1),
            }
        )

    static_cost = static_gpu_hours * hourly_cost
    auto_cost = auto_gpu_hours * hourly_cost
    savings = static_cost - auto_cost
    pct = (savings / static_cost * 100.0) if static_cost > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "hours_simulated": len(hourly_rps),
        "static_peak_replicas": static_replicas,
        "static_gpu_hours": static_gpu_hours,
        "autoscale_gpu_hours": auto_gpu_hours,
        "avg_active_replicas": round(auto_gpu_hours / len(hourly_rps), 2),
        "overloaded_hours": overloaded_hours,
        "static_cost_usd": round(static_cost, 2),
        "autoscale_cost_usd": round(auto_cost, 2),
        "cost_savings_usd": round(savings, 2),
        "savings_pct": round(pct, 2),
        "schedule": schedule,
    }


def estimate_fleet_cost(
    avg_replicas: float,
    on_demand_hourly_usd: float,
    reserved_share: float = 0.4,
    reserved_discount_pct: float = 35.0,
    spot_share: float = 0.2,
    spot_discount_pct: float = 60.0,
    hours_per_month: float = 730.0,
) -> dict[str, Any]:
    """Calculate GPU fleet cost across on-demand, reserved, and spot mixes."""
    reps = _num(avg_replicas, "avg_replicas", minimum=0.0)
    od_rate = _num(on_demand_hourly_usd, "on_demand_hourly_usd", minimum=0.0)
    r_share = _num(reserved_share, "reserved_share", minimum=0.0, maximum=1.0)
    s_share = _num(spot_share, "spot_share", minimum=0.0, maximum=1.0)
    if r_share + s_share > 1.0 + 1e-9:
        raise ValueError("'reserved_share' + 'spot_share' must be <= 1.0.")
    r_disc = _num(reserved_discount_pct, "reserved_discount_pct", minimum=0.0, maximum=80.0) / 100.0
    s_disc = _num(spot_discount_pct, "spot_discount_pct", minimum=0.0, maximum=90.0) / 100.0
    hours = _num(hours_per_month, "hours_per_month", minimum=1.0, maximum=744.0)

    od_share = max(0.0, 1.0 - r_share - s_share)
    blended_hourly_per_rep = od_rate * (
        od_share + r_share * (1.0 - r_disc) + s_share * (1.0 - s_disc)
    )
    all_od_monthly = reps * od_rate * hours
    mixed_monthly = reps * blended_hourly_per_rep * hours
    savings = all_od_monthly - mixed_monthly
    pct = (savings / all_od_monthly * 100.0) if all_od_monthly > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "avg_replicas": round(reps, 2),
        "instance_mix": {
            "on_demand_share": round(od_share, 3),
            "reserved_share": round(r_share, 3),
            "spot_share": round(s_share, 3),
        },
        "blended_hourly_per_replica_usd": round(blended_hourly_per_rep, 4),
        "all_on_demand_monthly_usd": round(all_od_monthly, 2),
        "mixed_daily_usd": round(reps * blended_hourly_per_rep * 24.0, 2),
        "mixed_monthly_usd": round(mixed_monthly, 2),
        "mixed_annual_usd": round(mixed_monthly * 12.0, 2),
        "monthly_savings_vs_on_demand_usd": round(savings, 2),
        "savings_pct": round(pct, 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "model_dynamic_batching":
        return model_dynamic_batching(
            base_latency_ms=args.get("base_latency_ms", 0),
            per_item_latency_ms=args.get("per_item_latency_ms", 0),
            max_batch_size=int(args.get("max_batch_size", 16)),
            batch_wait_timeout_ms=float(args.get("batch_wait_timeout_ms", 40.0)),
            sla_p95_ms=float(args.get("sla_p95_ms", 800.0)),
        )
    if name == "size_replica_count":
        return size_replica_count(
            target_rps=args.get("target_rps", 0),
            replica_throughput_rps=args.get("replica_throughput_rps", 0),
            service_latency_ms=float(args.get("service_latency_ms", 200.0)),
            max_utilization=float(args.get("max_utilization", 0.75)),
            min_replicas=int(args.get("min_replicas", 1)),
            warm_spare=int(args.get("warm_spare", 0)),
            hourly_cost_per_replica_usd=float(args.get("hourly_cost_per_replica_usd", 3.2)),
        )
    if name == "simulate_autoscale_curve":
        return simulate_autoscale_curve(
            hourly_rps=args.get("hourly_rps", []),
            replica_throughput_rps=args.get("replica_throughput_rps", 0),
            hourly_cost_per_replica_usd=float(args.get("hourly_cost_per_replica_usd", 3.2)),
            max_utilization=float(args.get("max_utilization", 0.75)),
            min_replicas=int(args.get("min_replicas", 1)),
            max_replicas=int(args.get("max_replicas", 64)),
            scale_down_step_cap=int(args.get("scale_down_step_cap", 4)),
        )
    if name == "estimate_fleet_cost":
        return estimate_fleet_cost(
            avg_replicas=args.get("avg_replicas", 0),
            on_demand_hourly_usd=args.get("on_demand_hourly_usd", 0),
            reserved_share=float(args.get("reserved_share", 0.4)),
            reserved_discount_pct=float(args.get("reserved_discount_pct", 35.0)),
            spot_share=float(args.get("spot_share", 0.2)),
            spot_discount_pct=float(args.get("spot_discount_pct", 60.0)),
            hours_per_month=float(args.get("hours_per_month", 730.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Inference Batch & Replica Autoscaling Modeler CLI")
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
