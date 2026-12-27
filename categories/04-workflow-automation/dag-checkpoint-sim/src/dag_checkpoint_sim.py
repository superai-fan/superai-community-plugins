"""Pure-stdlib crash-recovery checkpoint placement optimizer (Young/Daly)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-dag-checkpoint-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_young_daly",
        "description": "Compute Young and Daly optimal checkpoint intervals and efficiency.",
        "input_schema": {
            "type": "object",
            "required": ["checkpoint_cost_sec", "mtbf_sec"],
            "properties": {
                "checkpoint_cost_sec": {"type": "number"},
                "mtbf_sec": {"type": "number"},
                "recovery_cost_sec": {"type": "number"},
            },
        },
    },
    {
        "name": "simulate_recovery_cost",
        "description": "Estimate expected or replayed wasted recompute and wall-clock time.",
        "input_schema": {
            "type": "object",
            "required": ["job_duration_sec", "checkpoint_interval_sec", "checkpoint_cost_sec", "mtbf_sec"],
            "properties": {
                "job_duration_sec": {"type": "number"},
                "checkpoint_interval_sec": {"type": "number"},
                "checkpoint_cost_sec": {"type": "number"},
                "mtbf_sec": {"type": "number"},
                "recovery_cost_sec": {"type": "number"},
                "failure_times_sec": {"type": "array"},
            },
        },
    },
    {
        "name": "sweep_checkpoint_intervals",
        "description": "Evaluate a curve of candidate intervals to find the lowest wall-clock cost.",
        "input_schema": {
            "type": "object",
            "required": ["job_duration_sec", "checkpoint_cost_sec", "mtbf_sec"],
            "properties": {
                "job_duration_sec": {"type": "number"},
                "checkpoint_cost_sec": {"type": "number"},
                "mtbf_sec": {"type": "number"},
                "recovery_cost_sec": {"type": "number"},
                "candidate_intervals_sec": {"type": "array"},
            },
        },
    },
    {
        "name": "place_dag_checkpoints",
        "description": "Place crash-recovery checkpoints at DAG task boundaries under budget limits.",
        "input_schema": {
            "type": "object",
            "required": ["tasks", "mtbf_sec"],
            "properties": {
                "tasks": {"type": "array"},
                "mtbf_sec": {"type": "number"},
                "default_checkpoint_cost_sec": {"type": "number"},
                "recovery_cost_sec": {"type": "number"},
                "max_checkpoints": {"type": "integer"},
                "target_interval_sec": {"type": "number"},
            },
        },
    },
    {
        "name": "audit_checkpoint_policy",
        "description": "Audit a checkpoint policy for excessive waste, overhead, or misconfiguration.",
        "input_schema": {
            "type": "object",
            "required": ["policy"],
            "properties": {
                "policy": {"type": "object"},
            },
        },
    },
]


def _require_pos(value: Any, name: str) -> float:
    num = float(value)
    if num <= 0.0:
        raise ValueError(f"{name} must be > 0")
    return num


def _require_nonneg(value: Any, name: str) -> float:
    num = float(value)
    if num < 0.0:
        raise ValueError(f"{name} must be >= 0")
    return num


def _daly_interval(c_sec: float, m_sec: float) -> float:
    if c_sec < 0.5 * m_sec:
        return math.sqrt(2.0 * c_sec * m_sec) * (
            1.0 + (1.0 / 3.0) * math.sqrt(c_sec / (2.0 * m_sec)) + c_sec / (9.0 * m_sec)
        ) - c_sec
    return m_sec


def _expected_wall_clock(
    job_sec: float,
    interval_sec: float,
    c_sec: float,
    m_sec: float,
    r_sec: float,
) -> dict[str, float]:
    num_checkpoints = max(0.0, math.floor(job_sec / interval_sec))
    ckpt_overhead = num_checkpoints * c_sec
    productive_plus_ckpt = job_sec + ckpt_overhead
    lam = 1.0 / m_sec
    # Expected failures scales with productive + checkpoint time under constant hazard.
    per_failure_loss = 0.5 * interval_sec + r_sec + 0.5 * c_sec
    denom = max(0.05, 1.0 - lam * per_failure_loss)
    total_wall = productive_plus_ckpt / denom
    expected_failures = max(0.0, (total_wall - productive_plus_ckpt) / per_failure_loss) if per_failure_loss > 0 else 0.0
    wasted_recompute = expected_failures * (0.5 * interval_sec)
    recovery_overhead = expected_failures * r_sec
    ckpt_loss_on_fail = expected_failures * (0.5 * c_sec)
    overhead_ratio = (total_wall - job_sec) / job_sec if job_sec > 0 else 0.0
    efficiency = job_sec / total_wall if total_wall > 0 else 0.0
    return {
        "checkpoint_count": round(num_checkpoints, 2),
        "checkpoint_overhead_sec": round(ckpt_overhead, 2),
        "expected_failures": round(expected_failures, 4),
        "expected_wasted_recompute_sec": round(wasted_recompute, 2),
        "expected_recovery_sec": round(recovery_overhead, 2),
        "expected_ckpt_loss_sec": round(ckpt_loss_on_fail, 2),
        "expected_wall_clock_sec": round(total_wall, 2),
        "overhead_ratio": round(overhead_ratio, 4),
        "efficiency": round(efficiency, 4),
    }


def compute_young_daly(args: dict[str, Any]) -> dict[str, Any]:
    """Compute Young and Daly optimal checkpoint intervals."""
    c_sec = _require_pos(args.get("checkpoint_cost_sec"), "checkpoint_cost_sec")
    m_sec = _require_pos(args.get("mtbf_sec"), "mtbf_sec")
    r_sec = _require_nonneg(args.get("recovery_cost_sec", c_sec * 0.5), "recovery_cost_sec")

    young = math.sqrt(2.0 * c_sec * m_sec)
    daly = max(c_sec * 0.5, _daly_interval(c_sec, m_sec))
    regime = "normal" if c_sec < 0.5 * m_sec else "high_overhead_mtbf_capped"
    waste_young = _expected_wall_clock(m_sec, young, c_sec, m_sec, r_sec)
    waste_daly = _expected_wall_clock(m_sec, daly, c_sec, m_sec, r_sec)

    return {
        "checkpoint_cost_sec": round(c_sec, 2),
        "mtbf_sec": round(m_sec, 2),
        "recovery_cost_sec": round(r_sec, 2),
        "young_interval_sec": round(young, 2),
        "daly_interval_sec": round(daly, 2),
        "regime": regime,
        "recommended_interval_sec": round(daly, 2),
        "optimal_efficiency_est": waste_daly["efficiency"],
        "young_efficiency_est": waste_young["efficiency"],
        "checkpoints_per_mtbf": round(m_sec / daly, 2),
    }


def simulate_recovery_cost(args: dict[str, Any]) -> dict[str, Any]:
    """Compute analytical recovery cost or replay explicit failure timestamps."""
    job_sec = _require_pos(args.get("job_duration_sec"), "job_duration_sec")
    interval_sec = _require_pos(args.get("checkpoint_interval_sec"), "checkpoint_interval_sec")
    c_sec = _require_pos(args.get("checkpoint_cost_sec"), "checkpoint_cost_sec")
    m_sec = _require_pos(args.get("mtbf_sec"), "mtbf_sec")
    r_sec = _require_nonneg(args.get("recovery_cost_sec", c_sec * 0.5), "recovery_cost_sec")

    analytical = _expected_wall_clock(job_sec, interval_sec, c_sec, m_sec, r_sec)
    raw_failures = args.get("failure_times_sec")
    if raw_failures is None:
        return {
            "mode": "analytical",
            "job_duration_sec": round(job_sec, 2),
            "checkpoint_interval_sec": round(interval_sec, 2),
            **analytical,
        }

    if not isinstance(raw_failures, list):
        raise ValueError("failure_times_sec must be a list of numbers")
    failures = sorted(float(t) for t in raw_failures if 0.0 < float(t) < job_sec)

    last_ckpt_progress = 0.0
    total_recompute = 0.0
    total_recovery = 0.0
    events: list[dict[str, float]] = []
    for fail_t in failures:
        last_ckpt_progress = math.floor(fail_t / interval_sec) * interval_sec
        wasted = max(0.0, fail_t - last_ckpt_progress)
        total_recompute += wasted
        total_recovery += r_sec
        events.append(
            {
                "failure_at_progress_sec": round(fail_t, 2),
                "rollback_to_sec": round(last_ckpt_progress, 2),
                "wasted_recompute_sec": round(wasted, 2),
                "recovery_sec": round(r_sec, 2),
            }
        )

    num_ckpts = max(0, int(math.floor(job_sec / interval_sec)))
    ckpt_overhead = num_ckpts * c_sec
    replayed_wall = job_sec + ckpt_overhead + total_recompute + total_recovery
    return {
        "mode": "replay",
        "job_duration_sec": round(job_sec, 2),
        "checkpoint_interval_sec": round(interval_sec, 2),
        "checkpoint_count": num_ckpts,
        "checkpoint_overhead_sec": round(ckpt_overhead, 2),
        "failure_count": len(failures),
        "replayed_wasted_recompute_sec": round(total_recompute, 2),
        "replayed_recovery_sec": round(total_recovery, 2),
        "replayed_wall_clock_sec": round(replayed_wall, 2),
        "replayed_efficiency": round(job_sec / replayed_wall, 4) if replayed_wall > 0 else 0.0,
        "events": events,
        "analytical_baseline": analytical,
    }


def sweep_checkpoint_intervals(args: dict[str, Any]) -> dict[str, Any]:
    """Sweep candidate checkpoint intervals and return cost curve + optimum."""
    job_sec = _require_pos(args.get("job_duration_sec"), "job_duration_sec")
    c_sec = _require_pos(args.get("checkpoint_cost_sec"), "checkpoint_cost_sec")
    m_sec = _require_pos(args.get("mtbf_sec"), "mtbf_sec")
    r_sec = _require_nonneg(args.get("recovery_cost_sec", c_sec * 0.5), "recovery_cost_sec")

    opt = compute_young_daly(
        {"checkpoint_cost_sec": c_sec, "mtbf_sec": m_sec, "recovery_cost_sec": r_sec}
    )
    raw_candidates = args.get("candidate_intervals_sec")
    if raw_candidates is None:
        base = opt["daly_interval_sec"]
        multipliers = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0]
        candidates = sorted({round(max(c_sec, base * mult), 2) for mult in multipliers})
    else:
        if not isinstance(raw_candidates, list) or not raw_candidates:
            raise ValueError("candidate_intervals_sec must be a non-empty list")
        candidates = sorted({_require_pos(v, "candidate_interval") for v in raw_candidates})

    curve: list[dict[str, float]] = []
    for interval in candidates:
        metrics = _expected_wall_clock(job_sec, interval, c_sec, m_sec, r_sec)
        curve.append({"interval_sec": round(interval, 2), **metrics})

    best = min(curve, key=lambda row: row["expected_wall_clock_sec"])
    return {
        "daly_reference_sec": opt["daly_interval_sec"],
        "best_interval_sec": best["interval_sec"],
        "best_wall_clock_sec": best["expected_wall_clock_sec"],
        "best_efficiency": best["efficiency"],
        "curve": curve,
    }


def _topo_sort(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    indeg: dict[str, int] = {}
    adj: dict[str, list[str]] = {}
    for raw in tasks:
        if not isinstance(raw, dict) or not raw.get("id"):
            raise ValueError("each task must be an object with a non-empty id")
        tid = str(raw["id"])
        if tid in by_id:
            raise ValueError(f"duplicate task id: {tid}")
        _require_nonneg(raw.get("duration_sec", 0.0), f"task[{tid}].duration_sec")
        by_id[tid] = raw
        indeg[tid] = 0
        adj[tid] = []

    for tid, task in by_id.items():
        for dep in task.get("deps", []):
            dep_id = str(dep)
            if dep_id not in by_id:
                raise ValueError(f"task {tid} references unknown dependency {dep_id}")
            adj[dep_id].append(tid)
            indeg[tid] += 1

    queue = deque(sorted(tid for tid, deg in indeg.items() if deg == 0))
    order: list[dict[str, Any]] = []
    while queue:
        tid = queue.popleft()
        order.append(by_id[tid])
        for nxt in sorted(adj[tid]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)

    if len(order) != len(by_id):
        raise ValueError("task graph contains a dependency cycle")
    return order


def place_dag_checkpoints(args: dict[str, Any]) -> dict[str, Any]:
    """Place checkpoints at DAG task boundaries honoring interval and budget."""
    raw_tasks = args.get("tasks")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise ValueError("tasks must be a non-empty list")
    m_sec = _require_pos(args.get("mtbf_sec"), "mtbf_sec")
    default_c = _require_pos(args.get("default_checkpoint_cost_sec", 60.0), "default_checkpoint_cost_sec")
    r_sec = _require_nonneg(args.get("recovery_cost_sec", default_c * 0.5), "recovery_cost_sec")
    max_ckpts = args.get("max_checkpoints")
    if max_ckpts is not None and int(max_ckpts) < 0:
        raise ValueError("max_checkpoints must be >= 0")

    ordered = _topo_sort(raw_tasks)
    target = args.get("target_interval_sec")
    if target is None:
        target_interval = compute_young_daly(
            {"checkpoint_cost_sec": default_c, "mtbf_sec": m_sec, "recovery_cost_sec": r_sec}
        )["daly_interval_sec"]
    else:
        target_interval = _require_pos(target, "target_interval_sec")

    placements: list[dict[str, Any]] = []
    since_last_ckpt = 0.0
    total_duration = 0.0
    total_ckpt_cost = 0.0
    max_exposure = 0.0
    limit = int(max_ckpts) if max_ckpts is not None else None

    for idx, task in enumerate(ordered):
        dur = float(task.get("duration_sec", 0.0))
        ckpt_cost = float(task.get("checkpoint_cost_sec", default_c))
        total_duration += dur
        since_last_ckpt += dur
        is_last = idx == len(ordered) - 1
        can_place = limit is None or len(placements) < limit
        if not is_last and can_place and since_last_ckpt >= target_interval:
            placements.append(
                {
                    "after_task": str(task["id"]),
                    "elapsed_compute_sec": round(total_duration, 2),
                    "segment_duration_sec": round(since_last_ckpt, 2),
                    "checkpoint_cost_sec": round(ckpt_cost, 2),
                }
            )
            max_exposure = max(max_exposure, since_last_ckpt)
            total_ckpt_cost += ckpt_cost
            since_last_ckpt = 0.0

    max_exposure = max(max_exposure, since_last_ckpt)
    avg_seg = total_duration / (len(placements) + 1)
    baseline = _expected_wall_clock(total_duration, avg_seg, default_c, m_sec, r_sec) if total_duration > 0 else {}
    return {
        "task_count": len(ordered),
        "target_interval_sec": round(target_interval, 2),
        "checkpoint_count": len(placements),
        "total_compute_sec": round(total_duration, 2),
        "total_checkpoint_cost_sec": round(total_ckpt_cost, 2),
        "max_unprotected_exposure_sec": round(max_exposure, 2),
        "placements": placements,
        "estimated_efficiency": baseline.get("efficiency", 1.0),
    }


def audit_checkpoint_policy(args: dict[str, Any]) -> dict[str, Any]:
    """Score checkpoint policy health against MTBF and overhead guardrails."""
    policy = args.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")

    c_sec = _require_nonneg(policy.get("checkpoint_cost_sec", 60.0), "checkpoint_cost_sec")
    m_sec = _require_pos(policy.get("mtbf_sec", 14400.0), "mtbf_sec")
    interval_sec = _require_nonneg(policy.get("checkpoint_interval_sec", 0.0), "checkpoint_interval_sec")
    job_sec = _require_pos(policy.get("job_duration_sec", 3600.0), "job_duration_sec")

    findings: list[dict[str, str]] = []
    score = 100
    if interval_sec <= 0.0:
        findings.append({"severity": "high", "issue": "checkpointing_disabled", "detail": "checkpoint_interval_sec <= 0 leaves full job exposed"})
        score -= 45
    else:
        opt = _daly_interval(max(c_sec, 1.0), m_sec)
        ratio = interval_sec / opt if opt > 0 else 1.0
        if c_sec / interval_sec > 0.25:
            findings.append({"severity": "high", "issue": "excessive_overhead", "detail": "checkpoint cost consumes >25% of interval"})
            score -= 25
        if interval_sec > m_sec:
            findings.append({"severity": "high", "issue": "interval_exceeds_mtbf", "detail": "expected failure before reaching next checkpoint"})
            score -= 28
        elif ratio > 2.5:
            findings.append({"severity": "medium", "issue": "under_checkpointed", "detail": "interval exceeds 2.5x Daly optimum"})
            score -= 15
        elif ratio < 0.35:
            findings.append({"severity": "medium", "issue": "over_checkpointed", "detail": "interval is below 0.35x Daly optimum"})
            score -= 12
        if job_sec < interval_sec and job_sec > 0.5 * m_sec:
            findings.append({"severity": "low", "issue": "no_mid_job_checkpoint", "detail": "long job completes before first scheduled checkpoint"})
            score -= 8

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "compute_young_daly": compute_young_daly,
    "simulate_recovery_cost": simulate_recovery_cost,
    "sweep_checkpoint_intervals": sweep_checkpoint_intervals,
    "place_dag_checkpoints": place_dag_checkpoints,
    "audit_checkpoint_policy": audit_checkpoint_policy,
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
