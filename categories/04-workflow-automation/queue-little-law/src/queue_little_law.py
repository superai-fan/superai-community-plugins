"""Pure-stdlib Little's Law and exact M/M/c Erlang-C queueing capacity simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-queue-little-law"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_littles_law",
        "description": "Solve L = lambda * W given any two of arrival_rps, concurrency, or avg_time_sec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrival_rps": {"type": "number", "minimum": 0},
                "concurrency": {"type": "number", "minimum": 0},
                "avg_time_sec": {"type": "number", "minimum": 0},
            },
        },
    },
    {
        "name": "analyze_mmc_queue",
        "description": "Compute exact Erlang-C M/M/c utilization, wait probability, avg/p95 wait, and queue length.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrival_rps": {"type": "number", "minimum": 0.0001},
                "service_time_sec": {"type": "number", "minimum": 0.0001},
                "workers": {"type": "integer", "minimum": 1, "maximum": 500},
            },
            "required": ["arrival_rps", "service_time_sec", "workers"],
        },
    },
    {
        "name": "size_worker_pool",
        "description": "Find minimum worker count satisfying latency and utilization SLA targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrival_rps": {"type": "number", "minimum": 0.0001},
                "service_time_sec": {"type": "number", "minimum": 0.0001},
                "max_p95_wait_sec": {"type": "number", "minimum": 0.001},
                "max_avg_wait_sec": {"type": "number", "minimum": 0.001},
                "max_utilization": {"type": "number", "minimum": 0.1, "maximum": 0.99},
            },
            "required": ["arrival_rps", "service_time_sec"],
        },
    },
    {
        "name": "sweep_latency_curve",
        "description": "Generate cost-versus-latency curve across a worker-count range.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrival_rps": {"type": "number", "minimum": 0.0001},
                "service_time_sec": {"type": "number", "minimum": 0.0001},
                "min_workers": {"type": "integer", "minimum": 1},
                "max_workers": {"type": "integer", "minimum": 1},
                "worker_cost_per_hour": {"type": "number", "minimum": 0},
            },
            "required": ["arrival_rps", "service_time_sec", "min_workers", "max_workers"],
        },
    },
    {
        "name": "check_burst_saturation",
        "description": "Test baseline and peak-burst traffic multipliers against current worker capacity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrival_rps": {"type": "number", "minimum": 0.0001},
                "service_time_sec": {"type": "number", "minimum": 0.0001},
                "workers": {"type": "integer", "minimum": 1},
                "burst_multiplier": {"type": "number", "minimum": 1},
            },
            "required": ["arrival_rps", "service_time_sec", "workers"],
        },
    },
]


def _round(val: float, digits: int = 4) -> float:
    return round(float(val), digits)


def compute_littles_law(
    arrival_rps: float | None = None,
    concurrency: float | None = None,
    avg_time_sec: float | None = None,
) -> dict[str, Any]:
    """Solve L = lambda * W given exactly two of the three quantities."""
    provided = sum(x is not None for x in (arrival_rps, concurrency, avg_time_sec))
    if provided != 2:
        raise ValueError("provide exactly two of arrival_rps, concurrency, avg_time_sec")
    if concurrency is None:
        lam, w = float(arrival_rps), float(avg_time_sec)  # type: ignore[arg-type]
        if lam < 0 or w < 0:
            raise ValueError("inputs must be >= 0")
        l_val = lam * w
        solved = "concurrency"
    elif arrival_rps is None:
        l_val, w = float(concurrency), float(avg_time_sec)  # type: ignore[arg-type]
        if l_val < 0 or w <= 0:
            raise ValueError("concurrency must be >= 0 and avg_time_sec > 0")
        lam = l_val / w
        solved = "arrival_rps"
    else:
        lam, l_val = float(arrival_rps), float(concurrency)  # type: ignore[arg-type]
        if lam <= 0 or l_val < 0:
            raise ValueError("arrival_rps must be > 0 and concurrency >= 0")
        w = l_val / lam
        solved = "avg_time_sec"

    return {
        "solved_for": solved,
        "arrival_rps": _round(lam),
        "concurrency": _round(l_val),
        "avg_time_sec": _round(w),
    }


def _erlang_c(a: float, c: int) -> float:
    """Compute Erlang-C wait probability P(W_q > 0) for traffic intensity a = lambda / mu < c."""
    rho = a / c
    if rho >= 1.0:
        return 1.0
    # Use log-space terms for numerical stability on larger c.
    log_a = math.log(a) if a > 0 else float("-inf")
    sum_terms = 0.0
    for k in range(c):
        if a == 0:
            sum_terms = 1.0
            break
        sum_terms += math.exp(k * log_a - math.lgamma(k + 1))
    last_term = math.exp(c * log_a - math.lgamma(c + 1)) / (1.0 - rho) if a > 0 else 0.0
    return last_term / (sum_terms + last_term)


def analyze_mmc_queue(arrival_rps: float, service_time_sec: float, workers: int) -> dict[str, Any]:
    """Compute exact M/M/c Erlang-C queueing metrics."""
    if arrival_rps <= 0 or service_time_sec <= 0:
        raise ValueError("arrival_rps and service_time_sec must be > 0")
    if not isinstance(workers, int) or isinstance(workers, bool) or not (1 <= workers <= 500):
        raise ValueError("workers must be an integer between 1 and 500")

    mu = 1.0 / service_time_sec
    offered_load = arrival_rps * service_time_sec
    rho = offered_load / workers

    if rho >= 1.0:
        return {
            "arrival_rps": _round(arrival_rps),
            "service_time_sec": _round(service_time_sec),
            "workers": workers,
            "offered_load_erlangs": _round(offered_load),
            "utilization": _round(rho),
            "stable": False,
            "status": "saturated",
            "prob_wait": 1.0,
            "avg_wait_sec": None,
            "p95_wait_sec": None,
            "avg_total_time_sec": None,
            "avg_queue_len": None,
            "avg_system_len": None,
            "min_stable_workers": math.floor(offered_load) + 1,
        }

    p_wait = _erlang_c(offered_load, workers)
    rate_margin = workers * mu - arrival_rps
    avg_wait = p_wait / rate_margin
    avg_total = avg_wait + service_time_sec
    avg_q_len = arrival_rps * avg_wait
    avg_sys_len = arrival_rps * avg_total

    # For M/M/c, P(W_q > t) = p_wait * exp(-rate_margin * t).
    if p_wait <= 0.05:
        p95_wait = 0.0
    else:
        p95_wait = math.log(p_wait / 0.05) / rate_margin

    status = "critical" if rho >= 0.9 else ("tight" if rho >= 0.75 else "healthy")
    return {
        "arrival_rps": _round(arrival_rps),
        "service_time_sec": _round(service_time_sec),
        "workers": workers,
        "offered_load_erlangs": _round(offered_load),
        "utilization": _round(rho),
        "stable": True,
        "status": status,
        "prob_wait": _round(p_wait),
        "avg_wait_sec": _round(avg_wait),
        "p95_wait_sec": _round(p95_wait),
        "avg_total_time_sec": _round(avg_total),
        "avg_queue_len": _round(avg_q_len),
        "avg_system_len": _round(avg_sys_len),
        "min_stable_workers": math.floor(offered_load) + 1,
    }


def size_worker_pool(
    arrival_rps: float,
    service_time_sec: float,
    max_p95_wait_sec: float = 0.5,
    max_avg_wait_sec: float = 0.2,
    max_utilization: float = 0.8,
) -> dict[str, Any]:
    """Find smallest worker count meeting latency and utilization SLA targets."""
    if not (0.1 <= max_utilization <= 0.99):
        raise ValueError("max_utilization must be in [0.1, 0.99]")
    offered = arrival_rps * service_time_sec
    start_c = max(1, math.floor(offered) + 1)
    for c in range(start_c, min(501, start_c + 400)):
        metrics = analyze_mmc_queue(arrival_rps, service_time_sec, c)
        if (
            metrics["stable"]
            and metrics["utilization"] <= max_utilization
            and metrics["avg_wait_sec"] <= max_avg_wait_sec
            and metrics["p95_wait_sec"] <= max_p95_wait_sec
        ):
            return {
                "recommended_workers": c,
                "min_stable_workers": start_c,
                "targets": {
                    "max_p95_wait_sec": max_p95_wait_sec,
                    "max_avg_wait_sec": max_avg_wait_sec,
                    "max_utilization": max_utilization,
                },
                "metrics": metrics,
            }
    raise ValueError("could not satisfy targets within 500 workers")


def sweep_latency_curve(
    arrival_rps: float,
    service_time_sec: float,
    min_workers: int,
    max_workers: int,
    worker_cost_per_hour: float = 0.10,
) -> dict[str, Any]:
    """Generate worker-count versus latency and hourly-cost curve."""
    if min_workers < 1 or max_workers < min_workers or (max_workers - min_workers) > 60:
        raise ValueError("invalid worker range (max span 60)")
    points: list[dict[str, Any]] = []
    for c in range(min_workers, max_workers + 1):
        m = analyze_mmc_queue(arrival_rps, service_time_sec, c)
        points.append({
            "workers": c,
            "utilization": m["utilization"],
            "stable": m["stable"],
            "avg_wait_sec": m["avg_wait_sec"],
            "p95_wait_sec": m["p95_wait_sec"],
            "hourly_cost": _round(c * worker_cost_per_hour, 4),
        })
    return {"arrival_rps": arrival_rps, "service_time_sec": service_time_sec, "points": points}


def check_burst_saturation(
    arrival_rps: float,
    service_time_sec: float,
    workers: int,
    burst_multiplier: float = 2.0,
) -> dict[str, Any]:
    """Compare baseline and peak-burst traffic against current worker count."""
    if burst_multiplier < 1.0:
        raise ValueError("burst_multiplier must be >= 1.0")
    base = analyze_mmc_queue(arrival_rps, service_time_sec, workers)
    burst = analyze_mmc_queue(arrival_rps * burst_multiplier, service_time_sec, workers)
    return {
        "workers": workers,
        "burst_multiplier": burst_multiplier,
        "baseline": base,
        "burst": burst,
        "survives_burst": burst["stable"],
        "extra_workers_for_burst": max(0, burst["min_stable_workers"] - workers),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_littles_law":
            result = compute_littles_law(
                arrival_rps=args.get("arrival_rps"),
                concurrency=args.get("concurrency"),
                avg_time_sec=args.get("avg_time_sec"),
            )
        elif tool_name == "analyze_mmc_queue":
            result = analyze_mmc_queue(float(args["arrival_rps"]), float(args["service_time_sec"]), int(args["workers"]))
        elif tool_name == "size_worker_pool":
            result = size_worker_pool(
                float(args["arrival_rps"]),
                float(args["service_time_sec"]),
                float(args.get("max_p95_wait_sec", 0.5)),
                float(args.get("max_avg_wait_sec", 0.2)),
                float(args.get("max_utilization", 0.8)),
            )
        elif tool_name == "sweep_latency_curve":
            result = sweep_latency_curve(
                float(args["arrival_rps"]),
                float(args["service_time_sec"]),
                int(args["min_workers"]),
                int(args["max_workers"]),
                float(args.get("worker_cost_per_hour", 0.10)),
            )
        elif tool_name == "check_burst_saturation":
            result = check_burst_saturation(
                float(args["arrival_rps"]),
                float(args["service_time_sec"]),
                int(args["workers"]),
                float(args.get("burst_multiplier", 2.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Queueing and Little's Law simulator")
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
