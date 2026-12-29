"""Async Background Job & Webhook SLA Planner - stdlib only.

Applies exact Erlang-C / M/M/c queuing theory and Little's Law to compute
utilization, queue wait latency, minimum worker sizing, priority-lane
starvation audits, and retry headroom.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-remote-job-queue"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_mmc_queue",
        "description": "Compute exact Erlang-C / M/M/c queuing metrics including utilization, wait probability, Wq, W, Lq, and Little's Law L.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrival_rate_per_sec": {"type": "number", "description": "Mean job arrival rate lambda (jobs/sec)."},
                "avg_service_ms": {"type": "number", "description": "Mean service execution time per job (ms)."},
                "workers": {"type": "integer", "description": "Number of concurrent worker slots c (>= 1)."},
            },
            "required": ["arrival_rate_per_sec", "avg_service_ms", "workers"],
        },
    },
    {
        "name": "size_worker_pool",
        "description": "Solve for the minimum worker concurrency satisfying target mean queue wait SLA and utilization ceiling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrival_rate_per_sec": {"type": "number", "description": "Mean job arrival rate (jobs/sec)."},
                "avg_service_ms": {"type": "number", "description": "Mean job execution duration (ms)."},
                "max_wait_ms": {"type": "number", "description": "Maximum allowed mean queue wait Wq in ms (default 250)."},
                "max_utilization_pct": {"type": "number", "description": "Maximum allowed utilization percent (default 80.0)."},
                "max_workers": {"type": "integer", "description": "Search upper bound (default 200)."},
            },
            "required": ["arrival_rate_per_sec", "avg_service_ms"],
        },
    },
    {
        "name": "check_priority_starvation",
        "description": "Detect starvation risk across priority lanes sharing a fixed total worker capacity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_capacity_per_sec": {"type": "number", "description": "Total processing capacity (jobs/sec)."},
                "lanes": {"type": "array", "description": "List of {name, priority, arrival_rate_per_sec, reserved_pct} dicts."},
            },
            "required": ["total_capacity_per_sec", "lanes"],
        },
    },
    {
        "name": "evaluate_retry_headroom",
        "description": "Evaluate queue stability and headroom when transient job failures trigger retries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrival_rate_per_sec": {"type": "number", "description": "Primary logical job arrival rate (jobs/sec)."},
                "avg_service_ms": {"type": "number", "description": "Mean service duration (ms)."},
                "workers": {"type": "integer", "description": "Worker pool size."},
                "failure_rate": {"type": "number", "description": "Transient failure probability 0..0.9."},
                "max_retries": {"type": "integer", "description": "Max retries per job (default 2)."},
            },
            "required": ["arrival_rate_per_sec", "avg_service_ms", "workers", "failure_rate"],
        },
    },
]


def _erlang_c(c: int, traffic_intensity: float) -> float:
    rho = traffic_intensity / c
    if rho >= 1.0:
        return 1.0
    # Compute terms iteratively to avoid huge factorial overflow
    sum_terms = 0.0
    term = 1.0
    for n in range(c):
        if n > 0:
            term *= traffic_intensity / n
        sum_terms += term
    last_term = (term * (traffic_intensity / c)) / (1.0 - rho)
    return last_term / (sum_terms + last_term)


def analyze_mmc_queue(
    arrival_rate_per_sec: float,
    avg_service_ms: float,
    workers: int,
) -> dict[str, Any]:
    """Compute exact Erlang-C / M/M/c metrics and Little's Law counts."""
    lam = float(arrival_rate_per_sec)
    svc_ms = float(avg_service_ms)
    c = int(workers)
    if lam < 0 or not math.isfinite(lam):
        raise ValueError("arrival_rate_per_sec must be non-negative and finite")
    if svc_ms <= 0 or not math.isfinite(svc_ms):
        raise ValueError("avg_service_ms must be positive and finite")
    if isinstance(workers, bool) or c < 1 or c > 500:
        raise ValueError("workers must be an integer in 1..500")

    svc_sec = svc_ms / 1000.0
    mu = 1.0 / svc_sec
    traffic = lam / mu  # Offered load in Erlangs (a = lambda / mu)
    rho = traffic / c
    capacity_rps = c * mu

    if lam == 0.0:
        return {
            "stable": True,
            "workers": c,
            "arrival_rate_per_sec": lam,
            "service_rate_per_worker": round(mu, 4),
            "capacity_per_sec": round(capacity_rps, 4),
            "offered_load_erlangs": 0.0,
            "utilization_pct": 0.0,
            "wait_probability": 0.0,
            "mean_queue_wait_ms": 0.0,
            "mean_system_time_ms": round(svc_ms, 2),
            "p95_queue_wait_ms": 0.0,
            "avg_queue_length": 0.0,
            "avg_in_system": 0.0,
        }

    if rho >= 1.0:
        return {
            "stable": False,
            "workers": c,
            "arrival_rate_per_sec": lam,
            "service_rate_per_worker": round(mu, 4),
            "capacity_per_sec": round(capacity_rps, 4),
            "offered_load_erlangs": round(traffic, 4),
            "utilization_pct": round(rho * 100.0, 2),
            "wait_probability": 1.0,
            "mean_queue_wait_ms": -1.0,
            "mean_system_time_ms": -1.0,
            "p95_queue_wait_ms": -1.0,
            "avg_queue_length": -1.0,
            "avg_in_system": -1.0,
        }

    pw = _erlang_c(c, traffic)
    wq_sec = pw / (c * mu - lam)
    w_sec = wq_sec + svc_sec
    lq = lam * wq_sec
    l_sys = lam * w_sec  # Little's Law

    # Conditional exponential tail for M/M/c wait time
    rate = c * mu - lam
    if pw > 0.05:
        p95_wq_sec = max(0.0, math.log(pw / 0.05) / rate)
    else:
        p95_wq_sec = 0.0

    return {
        "stable": True,
        "workers": c,
        "arrival_rate_per_sec": lam,
        "service_rate_per_worker": round(mu, 4),
        "capacity_per_sec": round(capacity_rps, 4),
        "offered_load_erlangs": round(traffic, 4),
        "utilization_pct": round(rho * 100.0, 2),
        "wait_probability": round(pw, 4),
        "mean_queue_wait_ms": round(wq_sec * 1000.0, 2),
        "mean_system_time_ms": round(w_sec * 1000.0, 2),
        "p95_queue_wait_ms": round(p95_wq_sec * 1000.0, 2),
        "avg_queue_length": round(lq, 4),
        "avg_in_system": round(l_sys, 4),
    }


def size_worker_pool(
    arrival_rate_per_sec: float,
    avg_service_ms: float,
    max_wait_ms: float = 250.0,
    max_utilization_pct: float = 80.0,
    max_workers: int = 200,
) -> dict[str, Any]:
    """Find the minimum worker count satisfying wait SLA and utilization ceiling."""
    cap_w = max(1, min(500, int(max_workers)))
    wait_cap = max(0.0, float(max_wait_ms))
    util_cap = max(10.0, min(99.0, float(max_utilization_pct)))

    for c in range(1, cap_w + 1):
        res = analyze_mmc_queue(arrival_rate_per_sec, avg_service_ms, c)
        if res["stable"] and res["mean_queue_wait_ms"] <= wait_cap and res["utilization_pct"] <= util_cap:
            return {
                "found": True,
                "recommended_workers": c,
                "target_max_wait_ms": wait_cap,
                "target_max_utilization_pct": util_cap,
                "metrics": res,
            }

    return {
        "found": False,
        "recommended_workers": cap_w,
        "target_max_wait_ms": wait_cap,
        "target_max_utilization_pct": util_cap,
        "metrics": analyze_mmc_queue(arrival_rate_per_sec, avg_service_ms, cap_w),
    }


def check_priority_starvation(
    total_capacity_per_sec: float,
    lanes: list[dict[str, Any]],
) -> dict[str, Any]:
    """Detect starvation risk across prioritized lanes sharing total capacity."""
    total_cap = float(total_capacity_per_sec)
    if total_cap <= 0:
        raise ValueError("total_capacity_per_sec must be positive")
    if not isinstance(lanes, list) or not lanes:
        raise ValueError("lanes must be a non-empty list")

    ordered = sorted(lanes, key=lambda l: -int(l.get("priority", 1)))
    reserved_sum = sum(max(0.0, float(l.get("reserved_pct", 0.0))) for l in ordered)
    reserved_cap_total = total_cap * min(1.0, reserved_sum / 100.0)
    shared_pool = max(0.0, total_cap - reserved_cap_total)

    starved: list[str] = []
    report: list[dict[str, Any]] = []
    remaining_shared = shared_pool

    for lane in ordered:
        lname = str(lane.get("name") or "lane")
        prio = int(lane.get("priority", 1))
        arr = max(0.0, float(lane.get("arrival_rate_per_sec", 0.0)))
        res_pct = max(0.0, float(lane.get("reserved_pct", 0.0)))
        res_cap = total_cap * (res_pct / 100.0)
        effective_cap = res_cap + remaining_shared
        deficit = max(0.0, arr - effective_cap)
        used_shared = min(remaining_shared, max(0.0, arr - res_cap))
        remaining_shared = max(0.0, remaining_shared - used_shared)

        is_starved = deficit > 1e-9
        if is_starved:
            starved.append(lname)
        report.append(
            {
                "name": lname,
                "priority": prio,
                "arrival_rate_per_sec": arr,
                "reserved_capacity_per_sec": round(res_cap, 3),
                "effective_capacity_per_sec": round(effective_cap, 3),
                "deficit_per_sec": round(deficit, 3),
                "starved": is_starved,
            }
        )

    return {
        "healthy": len(starved) == 0,
        "total_capacity_per_sec": total_cap,
        "starved_lanes": starved,
        "lanes": report,
        "recommendation": (
            f"Add dedicated reserved_pct capacity or scale workers to relieve starved lane(s): {', '.join(starved)}."
            if starved
            else "All priority lanes have sufficient capacity without starvation."
        ),
    }


def evaluate_retry_headroom(
    arrival_rate_per_sec: float,
    avg_service_ms: float,
    workers: int,
    failure_rate: float,
    max_retries: int = 2,
) -> dict[str, Any]:
    """Compare baseline vs retry-amplified queue stability and headroom."""
    p = float(failure_rate)
    if p < 0.0 or p > 0.9:
        raise ValueError("failure_rate must be between 0.0 and 0.9")
    retries = max(0, min(8, int(max_retries)))
    amp = sum(p ** i for i in range(retries + 1))

    base_metrics = analyze_mmc_queue(arrival_rate_per_sec, avg_service_ms, workers)
    eff_arrival = float(arrival_rate_per_sec) * amp
    retry_metrics = analyze_mmc_queue(eff_arrival, avg_service_ms, workers)
    headroom_rps = round(retry_metrics["capacity_per_sec"] - eff_arrival, 3)

    return {
        "stable_under_retries": retry_metrics["stable"],
        "amplification_factor": round(amp, 4),
        "baseline_arrival_rps": float(arrival_rate_per_sec),
        "amplified_arrival_rps": round(eff_arrival, 4),
        "headroom_rps": headroom_rps,
        "baseline": base_metrics,
        "with_retries": retry_metrics,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "analyze_mmc_queue":
        return analyze_mmc_queue(
            arrival_rate_per_sec=args["arrival_rate_per_sec"],
            avg_service_ms=args["avg_service_ms"],
            workers=args["workers"],
        )
    if name == "size_worker_pool":
        return size_worker_pool(
            arrival_rate_per_sec=args["arrival_rate_per_sec"],
            avg_service_ms=args["avg_service_ms"],
            max_wait_ms=args.get("max_wait_ms", 250.0),
            max_utilization_pct=args.get("max_utilization_pct", 80.0),
            max_workers=args.get("max_workers", 200),
        )
    if name == "check_priority_starvation":
        return check_priority_starvation(
            total_capacity_per_sec=args["total_capacity_per_sec"],
            lanes=args["lanes"],
        )
    if name == "evaluate_retry_headroom":
        return evaluate_retry_headroom(
            arrival_rate_per_sec=args["arrival_rate_per_sec"],
            avg_service_ms=args["avg_service_ms"],
            workers=args["workers"],
            failure_rate=args["failure_rate"],
            max_retries=args.get("max_retries", 2),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Async Background Job & Webhook SLA Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
