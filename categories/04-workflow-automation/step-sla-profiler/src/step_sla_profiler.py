"""Pure-stdlib multi-step workflow latency profiler, straggler finder, and Amdahl analyzer."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-step-sla-profiler"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "profile_step_latencies",
        "description": "Compute mean, p50, p95, p99, tail ratio, and share for per-step duration samples.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "step_durations": {"type": "object"},
            },
            "required": ["step_durations"],
        },
    },
    {
        "name": "find_stragglers",
        "description": "Flag tail-latency stragglers exceeding tail_ratio or step SLA budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "step_durations": {"type": "object"},
                "tail_ratio_threshold": {"type": "number", "minimum": 1},
                "step_sla_ms": {"type": "object"},
            },
            "required": ["step_durations"],
        },
    },
    {
        "name": "analyze_amdahl_bounds",
        "description": "Compute serial/parallel fraction and Amdahl speedup across worker counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
                "worker_counts": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "check_workflow_sla",
        "description": "Validate end-to-end run durations against p50/p95/p99 SLA budgets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_durations_ms": {"type": "array", "items": {"type": "number"}},
                "sla_budgets_ms": {"type": "object"},
            },
            "required": ["run_durations_ms", "sla_budgets_ms"],
        },
    },
    {
        "name": "compare_profiles",
        "description": "Compare baseline vs candidate step-latency profiles for regressions and gains.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "candidate": {"type": "object"},
                "regression_pct_threshold": {"type": "number", "minimum": 0},
            },
            "required": ["baseline", "candidate"],
        },
    },
]


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _round(val: float, digits: int = 3) -> float:
    return round(float(val), digits)


def profile_step_latencies(step_durations: dict[str, list[float]]) -> dict[str, Any]:
    """Compute percentile stats and share of total mean latency per step."""
    if not isinstance(step_durations, dict) or not step_durations:
        raise ValueError("step_durations must be a non-empty object mapping step_id to duration lists")
    rows: list[dict[str, Any]] = []
    total_mean = 0.0

    for step_id, raw_vals in step_durations.items():
        if not isinstance(raw_vals, list) or not raw_vals:
            raise ValueError(f"step '{step_id}': durations must be a non-empty list")
        vals = sorted(float(v) for v in raw_vals)
        if vals[0] < 0:
            raise ValueError(f"step '{step_id}': durations must be >= 0")
        mean_v = sum(vals) / len(vals)
        p50 = _percentile(vals, 50)
        p95 = _percentile(vals, 95)
        p99 = _percentile(vals, 99)
        tail_ratio = (p99 / p50) if p50 > 0 else 1.0
        total_mean += mean_v
        rows.append({
            "step": str(step_id),
            "count": len(vals),
            "min_ms": _round(vals[0]),
            "mean_ms": _round(mean_v),
            "p50_ms": _round(p50),
            "p95_ms": _round(p95),
            "p99_ms": _round(p99),
            "max_ms": _round(vals[-1]),
            "tail_ratio": _round(tail_ratio, 2),
        })

    for row in rows:
        row["mean_share_pct"] = _round((row["mean_ms"] / total_mean * 100.0) if total_mean > 0 else 0.0, 2)
    rows.sort(key=lambda r: -r["p95_ms"])

    return {
        "step_count": len(rows),
        "total_mean_ms": _round(total_mean),
        "slowest_step": rows[0]["step"],
        "steps": rows,
    }


def find_stragglers(
    step_durations: dict[str, list[float]],
    tail_ratio_threshold: float = 2.5,
    step_sla_ms: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Identify steps with heavy tail latency or SLA budget violations."""
    prof = profile_step_latencies(step_durations)
    slas = step_sla_ms or {}
    stragglers: list[dict[str, Any]] = []

    for row in prof["steps"]:
        reasons: list[str] = []
        if row["tail_ratio"] >= tail_ratio_threshold:
            reasons.append(f"high_tail_ratio({row['tail_ratio']}x)")
        budget = slas.get(row["step"])
        if budget is not None and row["p95_ms"] > float(budget):
            reasons.append(f"p95_exceeds_sla({row['p95_ms']}>{float(budget)})")
        if reasons:
            stragglers.append({
                "step": row["step"],
                "p50_ms": row["p50_ms"],
                "p95_ms": row["p95_ms"],
                "p99_ms": row["p99_ms"],
                "tail_ratio": row["tail_ratio"],
                "reasons": reasons,
            })

    return {
        "tail_ratio_threshold": tail_ratio_threshold,
        "straggler_count": len(stragglers),
        "stragglers": stragglers,
    }


def analyze_amdahl_bounds(
    steps: list[dict[str, Any]],
    worker_counts: list[int] | None = None,
) -> dict[str, Any]:
    """Compute serial/parallel fractions and theoretical Amdahl speedup bounds."""
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    workers = worker_counts if worker_counts else [1, 2, 4, 8, 16]
    serial_ms = 0.0
    parallel_ms = 0.0

    for idx, s in enumerate(steps):
        if not isinstance(s, dict):
            raise ValueError(f"step[{idx}] must be an object")
        dur = float(s.get("duration_ms", 0.0))
        if dur < 0:
            raise ValueError("duration_ms must be >= 0")
        if bool(s.get("parallelizable", False)):
            parallel_ms += dur
        else:
            serial_ms += dur

    total_ms = serial_ms + parallel_ms
    serial_frac = (serial_ms / total_ms) if total_ms > 0 else 1.0
    parallel_frac = 1.0 - serial_frac
    max_speedup = (1.0 / serial_frac) if serial_frac > 0 else float("inf")

    projections: list[dict[str, Any]] = []
    for n in workers:
        n_int = max(1, int(n))
        sp = 1.0 / (serial_frac + parallel_frac / n_int) if total_ms > 0 else 1.0
        projections.append({
            "workers": n_int,
            "speedup": _round(sp, 3),
            "projected_ms": _round(total_ms / sp, 2),
        })

    return {
        "total_duration_ms": _round(total_ms, 2),
        "serial_ms": _round(serial_ms, 2),
        "parallel_ms": _round(parallel_ms, 2),
        "serial_fraction": _round(serial_frac, 4),
        "parallel_fraction": _round(parallel_frac, 4),
        "theoretical_max_speedup": _round(max_speedup, 3) if math.isfinite(max_speedup) else None,
        "projections": projections,
    }


def check_workflow_sla(run_durations_ms: list[float], sla_budgets_ms: dict[str, float]) -> dict[str, Any]:
    """Validate end-to-end run durations against p50/p95/p99 SLA budgets."""
    if not isinstance(run_durations_ms, list) or not run_durations_ms:
        raise ValueError("run_durations_ms must be a non-empty list")
    if not isinstance(sla_budgets_ms, dict) or not sla_budgets_ms:
        raise ValueError("sla_budgets_ms must be a non-empty object")
    vals = sorted(float(v) for v in run_durations_ms)
    observed = {
        "p50": _round(_percentile(vals, 50)),
        "p95": _round(_percentile(vals, 95)),
        "p99": _round(_percentile(vals, 99)),
        "max": _round(vals[-1]),
    }
    breaches: list[dict[str, Any]] = []
    for metric, budget in sla_budgets_ms.items():
        m_key = str(metric).lower().replace("_ms", "")
        if m_key in observed and observed[m_key] > float(budget):
            breaches.append({
                "metric": m_key,
                "observed_ms": observed[m_key],
                "budget_ms": float(budget),
                "overage_ms": _round(observed[m_key] - float(budget)),
            })
    return {
        "run_count": len(vals),
        "observed_ms": observed,
        "compliant": len(breaches) == 0,
        "breaches": breaches,
    }


def compare_profiles(
    baseline: dict[str, list[float]],
    candidate: dict[str, list[float]],
    regression_pct_threshold: float = 10.0,
) -> dict[str, Any]:
    """Compare baseline vs candidate step-latency profiles for regressions and gains."""
    b_prof = {r["step"]: r for r in profile_step_latencies(baseline)["steps"]}
    c_prof = {r["step"]: r for r in profile_step_latencies(candidate)["steps"]}
    diffs: list[dict[str, Any]] = []
    regressions: list[str] = []
    improvements: list[str] = []

    for step in sorted(set(b_prof.keys()) & set(c_prof.keys())):
        b95 = b_prof[step]["p95_ms"]
        c95 = c_prof[step]["p95_ms"]
        delta_pct = ((c95 - b95) / b95 * 100.0) if b95 > 0 else 0.0
        status = "regressed" if delta_pct > regression_pct_threshold else ("improved" if delta_pct < -regression_pct_threshold else "stable")
        if status == "regressed":
            regressions.append(step)
        elif status == "improved":
            improvements.append(step)
        diffs.append({
            "step": step,
            "baseline_p95_ms": b95,
            "candidate_p95_ms": c95,
            "delta_pct": _round(delta_pct, 2),
            "status": status,
        })

    return {
        "regression_pct_threshold": regression_pct_threshold,
        "regressed_steps": regressions,
        "improved_steps": improvements,
        "has_regressions": len(regressions) > 0,
        "steps": diffs,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "profile_step_latencies":
            result = profile_step_latencies(args["step_durations"])
        elif tool_name == "find_stragglers":
            result = find_stragglers(
                args["step_durations"],
                float(args.get("tail_ratio_threshold", 2.5)),
                args.get("step_sla_ms"),
            )
        elif tool_name == "analyze_amdahl_bounds":
            result = analyze_amdahl_bounds(args["steps"], args.get("worker_counts"))
        elif tool_name == "check_workflow_sla":
            result = check_workflow_sla(args["run_durations_ms"], args["sla_budgets_ms"])
        elif tool_name == "compare_profiles":
            result = compare_profiles(
                args["baseline"],
                args["candidate"],
                float(args.get("regression_pct_threshold", 10.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Workflow step SLA and latency profiler")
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
