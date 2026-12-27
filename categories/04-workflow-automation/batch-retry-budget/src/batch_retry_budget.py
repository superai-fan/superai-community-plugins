"""Pure-stdlib EDF and Least-Laxity deadline-driven batch scheduler simulator."""

from __future__ import annotations

import argparse
import heapq
import json
import sys
from typing import Any

PLUGIN_ID = "superai-batch-retry-budget"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "schedule_edf",
        "description": "Simulate Earliest Deadline First (EDF) batch scheduling across workers.",
        "input_schema": {
            "type": "object",
            "required": ["jobs"],
            "properties": {
                "jobs": {"type": "array"},
                "workers": {"type": "integer"},
            },
        },
    },
    {
        "name": "schedule_llf",
        "description": "Simulate Least-Laxity First (LLF) batch scheduling across workers.",
        "input_schema": {
            "type": "object",
            "required": ["jobs"],
            "properties": {
                "jobs": {"type": "array"},
                "workers": {"type": "integer"},
            },
        },
    },
    {
        "name": "compare_schedulers",
        "description": "Compare EDF, LLF, and FIFO schedulers on identical jobs and worker count.",
        "input_schema": {
            "type": "object",
            "required": ["jobs"],
            "properties": {
                "jobs": {"type": "array"},
                "workers": {"type": "integer"},
            },
        },
    },
    {
        "name": "check_schedulability",
        "description": "Compute utilization, feasibility bound, and spare capacity headroom.",
        "input_schema": {
            "type": "object",
            "required": ["jobs"],
            "properties": {
                "jobs": {"type": "array"},
                "workers": {"type": "integer"},
            },
        },
    },
    {
        "name": "audit_batch_jobs",
        "description": "Audit batch job definitions for infeasible deadlines and tight slack.",
        "input_schema": {
            "type": "object",
            "required": ["jobs"],
            "properties": {
                "jobs": {"type": "array"},
                "workers": {"type": "integer"},
            },
        },
    },
]


def _normalize_jobs(raw_jobs: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_jobs, list) or not raw_jobs:
        raise ValueError("jobs must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_jobs):
        if not isinstance(raw, dict):
            raise ValueError(f"jobs[{idx}] must be an object")
        jid = str(raw.get("id", f"job_{idx}"))
        release = float(raw.get("release", 0.0))
        duration = float(raw.get("duration", 0.0))
        deadline = float(raw.get("deadline", release + duration))
        priority = int(raw.get("priority", 1))
        if release < 0.0 or duration <= 0.0:
            raise ValueError(f"jobs[{idx}] requires release >= 0 and duration > 0")
        out.append(
            {
                "id": jid,
                "release": release,
                "duration": duration,
                "deadline": deadline,
                "priority": priority,
                "seq": idx,
            }
        )
    out.sort(key=lambda j: (j["release"], j["seq"]))
    return out


def _run_scheduler(jobs: list[dict[str, Any]], workers: int, policy: str) -> dict[str, Any]:
    if workers < 1:
        raise ValueError("workers must be >= 1")
    pending = list(jobs)
    ready: list[dict[str, Any]] = []
    free_at: list[float] = [0.0] * workers
    heapq.heapify(free_at)
    results: list[dict[str, Any]] = []
    idx = 0
    total_busy = 0.0
    missed = 0
    total_tardiness = 0.0

    while idx < len(pending) or ready:
        next_worker = free_at[0]
        if not ready and idx < len(pending) and pending[idx]["release"] > next_worker:
            next_time = pending[idx]["release"]
        else:
            next_time = next_worker
        while idx < len(pending) and pending[idx]["release"] <= next_time + 1e-9:
            ready.append(pending[idx])
            idx += 1
        if not ready:
            continue

        if policy == "edf":
            ready.sort(key=lambda j: (j["deadline"], -j["priority"], j["seq"]))
        elif policy == "llf":
            ready.sort(key=lambda j: (j["deadline"] - next_time - j["duration"], j["deadline"], j["seq"]))
        else:  # fifo
            ready.sort(key=lambda j: (j["release"], j["seq"]))

        job = ready.pop(0)
        w_free = heapq.heappop(free_at)
        start = max(w_free, job["release"])
        end = start + job["duration"]
        heapq.heappush(free_at, end)
        tardiness = max(0.0, end - job["deadline"])
        is_miss = end > job["deadline"] + 1e-9
        if is_miss:
            missed += 1
        total_tardiness += tardiness
        total_busy += job["duration"]
        results.append(
            {
                "id": job["id"],
                "start": round(start, 3),
                "end": round(end, 3),
                "deadline": job["deadline"],
                "tardiness": round(tardiness, 3),
                "missed": is_miss,
            }
        )

    makespan = max((r["end"] for r in results), default=0.0)
    miss_rate = missed / len(results) if results else 0.0
    return {
        "policy": policy,
        "workers": workers,
        "job_count": len(results),
        "missed_count": missed,
        "miss_rate": round(miss_rate, 4),
        "total_tardiness": round(total_tardiness, 3),
        "max_tardiness": round(max((r["tardiness"] for r in results), default=0.0), 3),
        "makespan": round(makespan, 3),
        "utilization": round(total_busy / (makespan * workers), 4) if makespan > 0 else 0.0,
        "schedule": results,
    }


def schedule_edf(args: dict[str, Any]) -> dict[str, Any]:
    """Run Earliest Deadline First (EDF) batch scheduling."""
    return _run_scheduler(_normalize_jobs(args.get("jobs")), int(args.get("workers", 1)), "edf")


def schedule_llf(args: dict[str, Any]) -> dict[str, Any]:
    """Run Least-Laxity First (LLF) batch scheduling."""
    return _run_scheduler(_normalize_jobs(args.get("jobs")), int(args.get("workers", 1)), "llf")


def compare_schedulers(args: dict[str, Any]) -> dict[str, Any]:
    """Compare EDF, LLF, and FIFO policies on identical job streams."""
    jobs = _normalize_jobs(args.get("jobs"))
    workers = int(args.get("workers", 1))
    runs = [_run_scheduler(jobs, workers, pol) for pol in ("edf", "llf", "fifo")]
    ranked = sorted(runs, key=lambda r: (r["missed_count"], r["total_tardiness"], r["makespan"]))
    return {
        "recommended": ranked[0]["policy"],
        "ranking": [r["policy"] for r in ranked],
        "comparison": [{k: v for k, v in r.items() if k != "schedule"} for r in ranked],
    }


def check_schedulability(args: dict[str, Any]) -> dict[str, Any]:
    """Check total demand against worker capacity over the job deadline horizon."""
    jobs = _normalize_jobs(args.get("jobs"))
    workers = int(args.get("workers", 1))
    if workers < 1:
        raise ValueError("workers must be >= 1")
    earliest = min(j["release"] for j in jobs)
    latest_due = max(j["deadline"] for j in jobs)
    horizon = max(0.001, latest_due - earliest)
    total_work = sum(j["duration"] for j in jobs)
    capacity = horizon * workers
    util = total_work / capacity
    headroom = max(0.0, 1.0 - util)
    infeasible = [j["id"] for j in jobs if j["duration"] > (j["deadline"] - j["release"])]
    return {
        "workers": workers,
        "horizon": round(horizon, 3),
        "total_work": round(total_work, 3),
        "available_capacity": round(capacity, 3),
        "utilization": round(util, 4),
        "headroom_ratio": round(headroom, 4),
        "infeasible_jobs": infeasible,
        "schedulable_bound": util <= 1.0 and not infeasible,
    }


def audit_batch_jobs(args: dict[str, Any]) -> dict[str, Any]:
    """Audit batch job set for infeasible deadlines, tight slack, and overload."""
    jobs = _normalize_jobs(args.get("jobs"))
    workers = int(args.get("workers", 1))
    check = check_schedulability({"jobs": jobs, "workers": workers})
    findings: list[dict[str, str]] = []
    score = 100

    if check["infeasible_jobs"]:
        findings.append({"severity": "high", "issue": "infeasible_deadlines", "detail": f"jobs exceed own window: {check['infeasible_jobs']}"})
        score -= 35
    if check["utilization"] > 1.0:
        findings.append({"severity": "high", "issue": "capacity_overload", "detail": f"utilization={check['utilization']} exceeds 1.0"})
        score -= 30
    elif check["utilization"] > 0.85:
        findings.append({"severity": "medium", "issue": "low_headroom", "detail": f"utilization={check['utilization']} leaves <15% headroom"})
        score -= 15

    tight = [j["id"] for j in jobs if 0.0 <= (j["deadline"] - j["release"] - j["duration"]) < 0.2 * j["duration"]]
    if tight:
        findings.append({"severity": "low", "issue": "tight_slack_jobs", "detail": f"jobs with <20% slack: {tight}"})
        score -= 8

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings, "schedulability": check}


_DISPATCH = {
    "schedule_edf": schedule_edf,
    "schedule_llf": schedule_llf,
    "compare_schedulers": compare_schedulers,
    "check_schedulability": check_schedulability,
    "audit_batch_jobs": audit_batch_jobs,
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
