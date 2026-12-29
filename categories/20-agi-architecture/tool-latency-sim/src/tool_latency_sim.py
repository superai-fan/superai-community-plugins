"""Sequential vs DAG-parallel agent tool latency simulator with retry-tail and critical-path analysis."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-tool-latency-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_execution_modes",
        "description": "Compare serial versus DAG-parallel total latency, speedup factor, and wave schedule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "max_concurrency": {"type": "integer", "default": 4},
                "llm_overhead_ms": {"type": "number", "default": 0.0},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "simulate_retry_tails",
        "description": "Run deterministic Monte Carlo sampling to estimate p50, p95, and p99 latency under retry tails.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "max_concurrency": {"type": "integer", "default": 4},
                "runs": {"type": "integer", "default": 300},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "find_critical_path",
        "description": "Compute earliest/latest start-finish times, critical path sequence, and node slack values.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "recommend_parallel_batches",
        "description": "Assign tool steps into concurrency-capped parallel execution batches honoring dependencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "max_concurrency": {"type": "integer", "default": 3},
            },
            "required": ["steps"],
        },
    },
]


def _normalize_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    seen: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for idx, raw in enumerate(steps):
        if not isinstance(raw, dict):
            raise ValueError(f"step at index {idx} must be an object")
        sid = str(raw.get("id", f"step-{idx + 1}"))
        if sid in seen:
            raise ValueError(f"duplicate step id: {sid}")
        seen.add(sid)
        p50 = max(0.0, float(raw.get("p50_ms", raw.get("latency_ms", 100.0))))
        p95 = max(p50, float(raw.get("p95_ms", p50 * 1.4)))
        deps = [str(d) for d in raw.get("depends_on", [])]
        normalized.append({
            "id": sid,
            "tool": str(raw.get("tool", sid)),
            "p50_ms": p50,
            "p95_ms": p95,
            "retry_prob": min(0.95, max(0.0, float(raw.get("retry_prob", 0.0)))),
            "max_retries": max(0, int(raw.get("max_retries", 1))),
            "backoff_ms": max(0.0, float(raw.get("backoff_ms", 50.0))),
            "depends_on": deps,
        })
    for step in normalized:
        for dep in step["depends_on"]:
            if dep not in seen:
                raise ValueError(f"step '{step['id']}' depends on unknown step '{dep}'")
    return normalized


def _topo_sort(steps: list[dict[str, Any]]) -> list[str]:
    by_id = {s["id"]: s for s in steps}
    in_deg = {s["id"]: len(s["depends_on"]) for s in steps}
    children: dict[str, list[str]] = {s["id"]: [] for s in steps}
    for s in steps:
        for d in s["depends_on"]:
            children[d].append(s["id"])
    ready = sorted([sid for sid, deg in in_deg.items() if deg == 0])
    order: list[str] = []
    while ready:
        cur = ready.pop(0)
        order.append(cur)
        for nxt in sorted(children[cur]):
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                ready.append(nxt)
        ready.sort()
    if len(order) != len(by_id):
        raise ValueError("dependency cycle detected in tool steps")
    return order


def _schedule_parallel(
    steps: list[dict[str, Any]],
    durations: dict[str, float],
    max_concurrency: int,
) -> tuple[float, list[dict[str, Any]]]:
    order = _topo_sort(steps)
    by_id = {s["id"]: s for s in steps}
    cap = max(1, int(max_concurrency))
    finish: dict[str, float] = {}
    worker_free = [0.0] * cap
    timeline: list[dict[str, Any]] = []

    remaining = set(order)
    while remaining:
        ready = [sid for sid in order if sid in remaining and all(d in finish for d in by_id[sid]["depends_on"])]
        ready.sort(key=lambda sid: (max((finish[d] for d in by_id[sid]["depends_on"]), default=0.0), -durations[sid], sid))
        chosen = ready[0]
        remaining.remove(chosen)
        dep_ready = max((finish[d] for d in by_id[chosen]["depends_on"]), default=0.0)
        slot_idx = min(range(cap), key=lambda i: worker_free[i])
        start = max(dep_ready, worker_free[slot_idx])
        end = start + durations[chosen]
        worker_free[slot_idx] = end
        finish[chosen] = end
        timeline.append({
            "id": chosen,
            "worker": slot_idx,
            "start_ms": round(start, 2),
            "end_ms": round(end, 2),
            "duration_ms": round(durations[chosen], 2),
        })

    makespan = max(finish.values(), default=0.0)
    return makespan, timeline


def _percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    pos = q * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return round(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac, 2)


def find_critical_path(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute critical path sequence and slack for each step using p50 durations."""
    norm = _normalize_steps(steps)
    order = _topo_sort(norm)
    by_id = {s["id"]: s for s in norm}
    children: dict[str, list[str]] = {s["id"]: [] for s in norm}
    for s in norm:
        for d in s["depends_on"]:
            children[d].append(s["id"])

    est: dict[str, float] = {}
    eft: dict[str, float] = {}
    for sid in order:
        st = max((eft[d] for d in by_id[sid]["depends_on"]), default=0.0)
        est[sid] = st
        eft[sid] = st + by_id[sid]["p50_ms"]

    total = max(eft.values(), default=0.0)
    lft: dict[str, float] = {}
    lst: dict[str, float] = {}
    for sid in reversed(order):
        end = min((lst[c] for c in children[sid]), default=total)
        lft[sid] = end
        lst[sid] = end - by_id[sid]["p50_ms"]

    nodes = []
    crit_ids = []
    for sid in order:
        slack = round(lst[sid] - est[sid], 4)
        is_crit = abs(slack) <= 1e-6
        if is_crit:
            crit_ids.append(sid)
        nodes.append({
            "id": sid,
            "duration_ms": round(by_id[sid]["p50_ms"], 2),
            "earliest_start_ms": round(est[sid], 2),
            "earliest_finish_ms": round(eft[sid], 2),
            "latest_start_ms": round(lst[sid], 2),
            "slack_ms": round(slack, 2),
            "is_critical": is_crit,
        })

    return {
        "plugin_id": PLUGIN_ID,
        "critical_path_ms": round(total, 2),
        "critical_path_ids": crit_ids,
        "node_schedule": nodes,
    }


def compare_execution_modes(
    steps: list[dict[str, Any]],
    max_concurrency: int = 4,
    llm_overhead_ms: float = 0.0,
) -> dict[str, Any]:
    """Compare serial vs bounded DAG-parallel latency and speedup factor."""
    norm = _normalize_steps(steps)
    durations = {s["id"]: s["p50_ms"] for s in norm}
    serial_ms = sum(durations.values()) + max(0.0, float(llm_overhead_ms))
    par_raw, timeline = _schedule_parallel(norm, durations, max_concurrency=max_concurrency)
    parallel_ms = par_raw + max(0.0, float(llm_overhead_ms))
    crit = find_critical_path(norm)
    speedup = round(serial_ms / parallel_ms, 3) if parallel_ms > 0 else 1.0
    saved_ms = round(serial_ms - parallel_ms, 2)
    return {
        "plugin_id": PLUGIN_ID,
        "step_count": len(norm),
        "max_concurrency": max(1, int(max_concurrency)),
        "serial_ms": round(serial_ms, 2),
        "parallel_ms": round(parallel_ms, 2),
        "time_saved_ms": saved_ms,
        "speedup_factor": speedup,
        "critical_path_ids": crit["critical_path_ids"],
        "critical_path_ms": crit["critical_path_ms"],
        "parallel_timeline": timeline,
    }


def _sample_step_duration(step: dict[str, Any], rng: random.Random) -> float:
    base = step["p50_ms"]
    spread = max(0.0, step["p95_ms"] - base)
    # Use a deterministic shifted exponential approximation matching p50 and p95.
    sigma = spread / 1.6449 if spread > 0 else 0.0
    total = 0.0
    attempts = 1 + step["max_retries"]
    for attempt in range(attempts):
        draw = max(0.0, rng.gauss(base, sigma)) if sigma > 0 else base
        total += draw
        if attempt < step["max_retries"] and rng.random() < step["retry_prob"]:
            total += step["backoff_ms"] * math.pow(2.0, attempt)
            continue
        break
    return total


def simulate_retry_tails(
    steps: list[dict[str, Any]],
    max_concurrency: int = 4,
    runs: int = 300,
    seed: int = 42,
) -> dict[str, Any]:
    """Run seeded Monte Carlo sampling to quantify serial vs parallel latency tails."""
    norm = _normalize_steps(steps)
    total_runs = max(20, min(5000, int(runs)))
    rng = random.Random(int(seed))
    serial_samples: list[float] = []
    parallel_samples: list[float] = []

    for _ in range(total_runs):
        durs = {s["id"]: _sample_step_duration(s, rng) for s in norm}
        serial_samples.append(sum(durs.values()))
        par_ms, _ = _schedule_parallel(norm, durs, max_concurrency=max_concurrency)
        parallel_samples.append(par_ms)

    serial_samples.sort()
    parallel_samples.sort()
    s_p95 = _percentile(serial_samples, 0.95)
    p_p95 = _percentile(parallel_samples, 0.95)
    return {
        "plugin_id": PLUGIN_ID,
        "runs": total_runs,
        "seed": int(seed),
        "serial": {
            "p50_ms": _percentile(serial_samples, 0.50),
            "p95_ms": s_p95,
            "p99_ms": _percentile(serial_samples, 0.99),
        },
        "parallel": {
            "p50_ms": _percentile(parallel_samples, 0.50),
            "p95_ms": p_p95,
            "p99_ms": _percentile(parallel_samples, 0.99),
        },
        "p95_speedup_factor": round(s_p95 / p_p95, 3) if p_p95 > 0 else 1.0,
    }


def recommend_parallel_batches(
    steps: list[dict[str, Any]],
    max_concurrency: int = 3,
) -> dict[str, Any]:
    """Group DAG steps into concurrency-capped execution waves."""
    norm = _normalize_steps(steps)
    order = _topo_sort(norm)
    by_id = {s["id"]: s for s in norm}
    cap = max(1, int(max_concurrency))
    done: set[str] = set()
    batches: list[dict[str, Any]] = []

    while len(done) < len(norm):
        ready = [sid for sid in order if sid not in done and all(d in done for d in by_id[sid]["depends_on"])]
        ready.sort(key=lambda sid: (-by_id[sid]["p50_ms"], sid))
        chunk = ready[:cap]
        est_ms = max(by_id[sid]["p50_ms"] for sid in chunk)
        batches.append({
            "wave": len(batches) + 1,
            "step_ids": chunk,
            "parallel_width": len(chunk),
            "wave_latency_ms": round(est_ms, 2),
        })
        done.update(chunk)

    return {
        "plugin_id": PLUGIN_ID,
        "max_concurrency": cap,
        "wave_count": len(batches),
        "total_estimated_ms": round(sum(b["wave_latency_ms"] for b in batches), 2),
        "waves": batches,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "compare_execution_modes":
        return compare_execution_modes(
            steps=args["steps"],
            max_concurrency=int(args.get("max_concurrency", 4)),
            llm_overhead_ms=float(args.get("llm_overhead_ms", 0.0)),
        )
    if name == "simulate_retry_tails":
        return simulate_retry_tails(
            steps=args["steps"],
            max_concurrency=int(args.get("max_concurrency", 4)),
            runs=int(args.get("runs", 300)),
            seed=int(args.get("seed", 42)),
        )
    if name == "find_critical_path":
        return find_critical_path(steps=args["steps"])
    if name == "recommend_parallel_batches":
        return recommend_parallel_batches(
            steps=args["steps"],
            max_concurrency=int(args.get("max_concurrency", 3)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Sequential vs Parallel Agent Latency Model CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
