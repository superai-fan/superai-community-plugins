"""Pure-stdlib CI build-matrix expander, LPT shard packer, concurrency simulator, and DAG wave planner."""

from __future__ import annotations

import argparse
import copy
import heapq
import itertools
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-matrix-job-planner"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "expand_matrix",
        "description": "Expand matrix dimensions via Cartesian product with include and exclude rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "object"},
                "include": {"type": "array", "items": {"type": "object"}},
                "exclude": {"type": "array", "items": {"type": "object"}},
                "default_duration_sec": {"type": "number", "minimum": 0},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "pack_shards",
        "description": "Balance jobs across N shards using Longest Processing Time first (LPT) packing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "shard_count": {"type": "integer", "minimum": 1},
            },
            "required": ["jobs", "shard_count"],
        },
    },
    {
        "name": "simulate_execution",
        "description": "Simulate max_parallel concurrency, fail_fast cancellation, and job dependencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "max_parallel": {"type": "integer", "minimum": 1},
                "fail_fast": {"type": "boolean"},
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "build_wave_dag",
        "description": "Compute topological execution waves and critical path duration from job dependencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "optimize_matrix_plan",
        "description": "Expand a matrix, pack balanced shards, and estimate wall-clock and runner cost metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "object"},
                "include": {"type": "array", "items": {"type": "object"}},
                "exclude": {"type": "array", "items": {"type": "object"}},
                "shard_count": {"type": "integer", "minimum": 1},
                "max_parallel": {"type": "integer", "minimum": 1},
                "cost_per_minute": {"type": "number", "minimum": 0},
                "duration_by_axis": {"type": "object"},
                "default_duration_sec": {"type": "number", "minimum": 0},
            },
            "required": ["matrix"],
        },
    },
]


def _matches_partial(combo: dict[str, Any], pattern: dict[str, Any]) -> bool:
    return all(combo.get(k) == v for k, v in pattern.items())


def _job_id_for_combo(combo: dict[str, Any], keys: list[str], index: int) -> str:
    if "id" in combo and combo["id"]:
        return str(combo["id"])
    parts = [f"{k}={combo[k]}" for k in keys if k in combo]
    return "|".join(parts) if parts else f"job_{index + 1}"


def expand_matrix(
    matrix: dict[str, Any],
    include: list[dict[str, Any]] | None = None,
    exclude: list[dict[str, Any]] | None = None,
    default_duration_sec: float = 60.0,
) -> dict[str, Any]:
    """Expand a matrix definition with exclude filtering and include augment/append rules."""
    if not isinstance(matrix, dict) or not matrix:
        raise ValueError("matrix must be a non-empty object")
    if default_duration_sec < 0:
        raise ValueError("default_duration_sec must be >= 0")

    axis_keys = list(matrix.keys())
    axis_values: list[list[Any]] = []
    for k in axis_keys:
        vals = matrix[k]
        if not isinstance(vals, list) or not vals:
            raise ValueError(f"matrix axis '{k}' must be a non-empty list")
        axis_values.append(vals)

    base_combos = [dict(zip(axis_keys, prod)) for prod in itertools.product(*axis_values)]
    raw_count = len(base_combos)

    exclude_rules = exclude or []
    include_rules = include or []
    if not isinstance(exclude_rules, list) or not isinstance(include_rules, list):
        raise ValueError("include and exclude must be lists of objects")

    kept: list[dict[str, Any]] = []
    excluded_count = 0
    for combo in base_combos:
        if any(_matches_partial(combo, rule) for rule in exclude_rules if isinstance(rule, dict)):
            excluded_count += 1
            continue
        kept.append(copy.deepcopy(combo))

    augmented_count = 0
    appended_count = 0
    for rule in include_rules:
        if not isinstance(rule, dict):
            raise ValueError("each include rule must be an object")
        match_keys = [k for k in axis_keys if k in rule]
        matched_any = False
        if match_keys:
            matcher = {k: rule[k] for k in match_keys}
            for combo in kept:
                if _matches_partial(combo, matcher):
                    combo.update(copy.deepcopy(rule))
                    matched_any = True
                    augmented_count += 1
        if not matched_any:
            kept.append(copy.deepcopy(rule))
            appended_count += 1

    jobs: list[dict[str, Any]] = []
    for idx, combo in enumerate(kept):
        dur = float(combo.get("duration_sec", default_duration_sec))
        jid = _job_id_for_combo(combo, axis_keys, idx)
        job_entry = {
            "id": jid,
            "duration_sec": round(dur, 3),
            "vars": combo,
        }
        if "needs" in combo and isinstance(combo["needs"], list):
            job_entry["needs"] = list(combo["needs"])
        if "outcome" in combo:
            job_entry["outcome"] = combo["outcome"]
        jobs.append(job_entry)

    return {
        "axes": axis_keys,
        "cartesian_count": raw_count,
        "excluded_count": excluded_count,
        "augmented_count": augmented_count,
        "appended_count": appended_count,
        "job_count": len(jobs),
        "total_duration_sec": round(sum(j["duration_sec"] for j in jobs), 3),
        "jobs": jobs,
    }


def _normalize_jobs(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("jobs must be a non-empty list of objects")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(jobs):
        if not isinstance(raw, dict):
            raise ValueError(f"job[{idx}] must be an object")
        jid = str(raw.get("id") or f"job_{idx + 1}")
        if jid in seen:
            raise ValueError(f"duplicate job id: '{jid}'")
        seen.add(jid)
        dur = float(raw.get("duration_sec", 60.0))
        if dur < 0:
            raise ValueError(f"job '{jid}': duration_sec must be >= 0")
        outcome = str(raw.get("outcome", "pass")).strip().lower()
        if outcome not in ("pass", "fail"):
            raise ValueError(f"job '{jid}': outcome must be 'pass' or 'fail'")
        needs_raw = raw.get("needs", [])
        if not isinstance(needs_raw, list):
            raise ValueError(f"job '{jid}': needs must be a list of job IDs")
        normalized.append({
            "id": jid,
            "duration_sec": dur,
            "outcome": outcome,
            "needs": [str(n) for n in needs_raw],
            "raw": raw,
        })
    return normalized


def pack_shards(jobs: list[dict[str, Any]], shard_count: int) -> dict[str, Any]:
    """Pack jobs into shard_count shards using Longest Processing Time first (LPT)."""
    if not isinstance(shard_count, int) or isinstance(shard_count, bool) or shard_count < 1:
        raise ValueError("shard_count must be an integer >= 1")
    norm = _normalize_jobs(jobs)
    effective_shards = min(shard_count, len(norm))
    sorted_jobs = sorted(norm, key=lambda j: (-j["duration_sec"], j["id"]))

    heap: list[tuple[float, int]] = [(0.0, i) for i in range(effective_shards)]
    heapq.heapify(heap)
    buckets: list[list[dict[str, Any]]] = [[] for _ in range(effective_shards)]
    totals = [0.0 for _ in range(effective_shards)]

    for job in sorted_jobs:
        load, idx = heapq.heappop(heap)
        buckets[idx].append({"id": job["id"], "duration_sec": round(job["duration_sec"], 3)})
        new_load = load + job["duration_sec"]
        totals[idx] = new_load
        heapq.heappush(heap, (new_load, idx))

    makespan = max(totals) if totals else 0.0
    total_work = sum(totals)
    ideal = total_work / effective_shards if effective_shards else 0.0
    min_load = min(totals) if totals else 0.0
    balance_ratio = (min_load / makespan) if makespan > 0 else 1.0
    skew_sec = makespan - min_load

    shards = [
        {
            "shard_index": i,
            "job_count": len(buckets[i]),
            "total_duration_sec": round(totals[i], 3),
            "jobs": buckets[i],
        }
        for i in range(effective_shards)
    ]

    return {
        "requested_shards": shard_count,
        "effective_shards": effective_shards,
        "total_jobs": len(norm),
        "total_duration_sec": round(total_work, 3),
        "ideal_duration_sec": round(ideal, 3),
        "makespan_sec": round(makespan, 3),
        "skew_sec": round(skew_sec, 3),
        "balance_ratio": round(balance_ratio, 4),
        "shards": shards,
    }


def build_wave_dag(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute topological execution waves and critical path duration."""
    norm = _normalize_jobs(jobs)
    by_id = {j["id"]: j for j in norm}

    for j in norm:
        for dep in j["needs"]:
            if dep not in by_id:
                raise ValueError(f"job '{j['id']}' depends on unknown job '{dep}'")

    indegree = {j["id"]: len(set(j["needs"])) for j in norm}
    children: dict[str, list[str]] = {j["id"]: [] for j in norm}
    for j in norm:
        for dep in set(j["needs"]):
            children[dep].append(j["id"])

    waves: list[dict[str, Any]] = []
    ready = sorted(jid for jid, deg in indegree.items() if deg == 0)
    processed = 0
    earliest_finish: dict[str, float] = {}

    while ready:
        wave_jobs = ready
        next_ready: list[str] = []
        wave_dur = max(by_id[jid]["duration_sec"] for jid in wave_jobs)
        for jid in wave_jobs:
            processed += 1
            deps = set(by_id[jid]["needs"])
            start = max((earliest_finish[d] for d in deps), default=0.0)
            earliest_finish[jid] = start + by_id[jid]["duration_sec"]
            for ch in children[jid]:
                indegree[ch] -= 1
                if indegree[ch] == 0:
                    next_ready.append(ch)
        waves.append({
            "wave_index": len(waves),
            "job_ids": wave_jobs,
            "job_count": len(wave_jobs),
            "wave_max_duration_sec": round(wave_dur, 3),
        })
        ready = sorted(next_ready)

    if processed != len(norm):
        cycled = sorted(jid for jid, deg in indegree.items() if deg > 0)
        raise ValueError(f"dependency cycle detected involving jobs: {cycled}")

    critical_path = max(earliest_finish.values()) if earliest_finish else 0.0
    return {
        "job_count": len(norm),
        "wave_count": len(waves),
        "max_wave_width": max((w["job_count"] for w in waves), default=0),
        "critical_path_sec": round(critical_path, 3),
        "total_duration_sec": round(sum(j["duration_sec"] for j in norm), 3),
        "waves": waves,
    }


def simulate_execution(
    jobs: list[dict[str, Any]],
    max_parallel: int = 4,
    fail_fast: bool = True,
) -> dict[str, Any]:
    """Simulate concurrency-limited job execution with optional fail-fast cancellation."""
    if not isinstance(max_parallel, int) or isinstance(max_parallel, bool) or max_parallel < 1:
        raise ValueError("max_parallel must be an integer >= 1")
    norm = _normalize_jobs(jobs)
    build_wave_dag(jobs)
    by_id = {j["id"]: j for j in norm}

    statuses: dict[str, str] = {j["id"]: "pending" for j in norm}
    running: list[tuple[float, str, float]] = []
    timeline: list[dict[str, Any]] = []
    now = 0.0
    fail_triggered = False

    def deps_passed(jid: str) -> bool:
        return all(statuses[d] == "passed" for d in by_id[jid]["needs"])

    def deps_blocked(jid: str) -> bool:
        return any(statuses[d] in ("failed", "cancelled", "skipped") for d in by_id[jid]["needs"])

    while True:
        # Cancel/skip pending blocked jobs.
        for j in norm:
            jid = j["id"]
            if statuses[jid] == "pending":
                if fail_triggered and fail_fast:
                    statuses[jid] = "cancelled"
                    timeline.append({"id": jid, "status": "cancelled", "start_sec": round(now, 3), "end_sec": round(now, 3), "duration_sec": 0.0})
                elif deps_blocked(jid):
                    statuses[jid] = "skipped"
                    timeline.append({"id": jid, "status": "skipped", "start_sec": round(now, 3), "end_sec": round(now, 3), "duration_sec": 0.0})

        # Launch eligible jobs up to max_parallel.
        ready = [j["id"] for j in norm if statuses[j["id"]] == "pending" and deps_passed(j["id"])]
        for jid in ready:
            if len(running) >= max_parallel:
                break
            dur = by_id[jid]["duration_sec"]
            statuses[jid] = "running"
            heapq.heappush(running, (now + dur, jid, now))

        if not running:
            break

        end_t, done_id, start_t = heapq.heappop(running)
        now = end_t
        if statuses[done_id] == "cancelled":
            continue
        outcome = "passed" if by_id[done_id]["outcome"] == "pass" else "failed"
        statuses[done_id] = outcome
        timeline.append({
            "id": done_id,
            "status": outcome,
            "start_sec": round(start_t, 3),
            "end_sec": round(end_t, 3),
            "duration_sec": round(end_t - start_t, 3),
        })
        if outcome == "failed" and fail_fast:
            fail_triggered = True
            # Cancel remaining in-flight jobs at failure instant.
            inflight = running
            running = []
            for _, rid, r_start in inflight:
                statuses[rid] = "cancelled"
                timeline.append({
                    "id": rid,
                    "status": "cancelled",
                    "start_sec": round(r_start, 3),
                    "end_sec": round(now, 3),
                    "duration_sec": round(max(0.0, now - r_start), 3),
                })

    counts = {
        "passed": sum(1 for s in statuses.values() if s == "passed"),
        "failed": sum(1 for s in statuses.values() if s == "failed"),
        "cancelled": sum(1 for s in statuses.values() if s == "cancelled"),
        "skipped": sum(1 for s in statuses.values() if s == "skipped"),
    }
    runner_seconds = round(sum(t["duration_sec"] for t in timeline), 3)
    overall = "failed" if counts["failed"] > 0 else "passed"
    return {
        "overall_status": overall,
        "max_parallel": max_parallel,
        "fail_fast": fail_fast,
        "makespan_sec": round(now, 3),
        "runner_seconds": runner_seconds,
        "counts": counts,
        "timeline": sorted(timeline, key=lambda e: (e["start_sec"], e["id"])),
    }


def optimize_matrix_plan(
    matrix: dict[str, Any],
    include: list[dict[str, Any]] | None = None,
    exclude: list[dict[str, Any]] | None = None,
    shard_count: int = 1,
    max_parallel: int = 4,
    cost_per_minute: float = 0.008,
    duration_by_axis: dict[str, dict[str, float]] | None = None,
    default_duration_sec: float = 60.0,
) -> dict[str, Any]:
    """Expand a matrix, apply duration multipliers, pack shards, and estimate runtime & cost."""
    expanded = expand_matrix(matrix, include=include, exclude=exclude, default_duration_sec=default_duration_sec)
    jobs = expanded["jobs"]
    if duration_by_axis:
        for job in jobs:
            dur = float(job["duration_sec"])
            for axis, mapping in duration_by_axis.items():
                val = str(job["vars"].get(axis, ""))
                if isinstance(mapping, dict) and val in mapping:
                    dur *= float(mapping[val])
            job["duration_sec"] = round(dur, 3)

    sharded = pack_shards(jobs, shard_count=shard_count)
    sim = simulate_execution(jobs, max_parallel=max_parallel, fail_fast=False)
    total_minutes = sim["runner_seconds"] / 60.0
    speedup = (sim["runner_seconds"] / sim["makespan_sec"]) if sim["makespan_sec"] > 0 else 1.0
    return {
        "job_count": len(jobs),
        "excluded_count": expanded["excluded_count"],
        "max_parallel": max_parallel,
        "estimated_wall_clock_sec": sim["makespan_sec"],
        "total_runner_sec": sim["runner_seconds"],
        "parallel_speedup": round(speedup, 3),
        "estimated_cost": round(total_minutes * cost_per_minute, 6),
        "shard_summary": {
            "effective_shards": sharded["effective_shards"],
            "makespan_sec": sharded["makespan_sec"],
            "balance_ratio": sharded["balance_ratio"],
            "skew_sec": sharded["skew_sec"],
        },
        "shards": sharded["shards"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "expand_matrix":
            result = expand_matrix(
                args["matrix"],
                include=args.get("include"),
                exclude=args.get("exclude"),
                default_duration_sec=float(args.get("default_duration_sec", 60.0)),
            )
        elif tool_name == "pack_shards":
            result = pack_shards(args["jobs"], int(args["shard_count"]))
        elif tool_name == "simulate_execution":
            result = simulate_execution(
                args["jobs"],
                max_parallel=int(args.get("max_parallel", 4)),
                fail_fast=bool(args.get("fail_fast", True)),
            )
        elif tool_name == "build_wave_dag":
            result = build_wave_dag(args["jobs"])
        elif tool_name == "optimize_matrix_plan":
            result = optimize_matrix_plan(
                args["matrix"],
                include=args.get("include"),
                exclude=args.get("exclude"),
                shard_count=int(args.get("shard_count", 1)),
                max_parallel=int(args.get("max_parallel", 4)),
                cost_per_minute=float(args.get("cost_per_minute", 0.008)),
                duration_by_axis=args.get("duration_by_axis"),
                default_duration_sec=float(args.get("default_duration_sec", 60.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Build matrix and shard planner")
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
