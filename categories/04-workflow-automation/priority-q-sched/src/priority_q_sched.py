"""Pure-stdlib WFQ and DRR multi-tenant queue scheduler simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-priority-q-sched"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_drr",
        "description": "Simulate Deficit Round-Robin (DRR) scheduling across weighted tenant queues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "weights": {"type": "object"},
                "base_quantum": {"type": "number", "minimum": 1},
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "simulate_wfq",
        "description": "Simulate Weighted Fair Queueing (WFQ) using virtual finish-time tags.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "weights": {"type": "object"},
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "compute_jains_index",
        "description": "Compute Jain's fairness index across tenant throughput allocations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "allocations": {"type": "object"},
                "weights": {"type": "object"},
            },
            "required": ["allocations"],
        },
    },
    {
        "name": "detect_starvation",
        "description": "Detect starving or hoarding tenant classes from a dispatch trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dispatch": {"type": "array", "items": {"type": "object"}},
                "max_wait_threshold": {"type": "number", "minimum": 0},
                "hoard_share_pct": {"type": "number", "minimum": 10, "maximum": 100},
            },
            "required": ["dispatch"],
        },
    },
    {
        "name": "compare_schedulers",
        "description": "Compare strict priority, DRR, and WFQ on an identical workload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "weights": {"type": "object"},
                "base_quantum": {"type": "number", "minimum": 1},
            },
            "required": ["jobs"],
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


def _normalize_jobs(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("jobs must be a non-empty list of objects")
    norm: list[dict[str, Any]] = []
    for idx, j in enumerate(jobs):
        if not isinstance(j, dict):
            raise ValueError(f"job[{idx}] must be an object")
        sz = float(j.get("size", 1.0))
        if sz <= 0:
            raise ValueError(f"job[{idx}]: size must be > 0")
        norm.append({
            "id": str(j.get("id") or f"job_{idx + 1}"),
            "tenant": str(j.get("tenant") or j.get("class") or "default"),
            "size": sz,
            "arrival": float(j.get("arrival", 0.0)),
            "priority": float(j.get("priority", 0.0)),
        })
    return norm


def compute_jains_index(allocations: dict[str, float], weights: dict[str, float] | None = None) -> dict[str, Any]:
    """Compute Jain's fairness index across tenant allocations (normalized by weights if given)."""
    if not isinstance(allocations, dict) or not allocations:
        raise ValueError("allocations must be a non-empty object")
    w_map = weights or {}
    ratios = []
    for k, val in allocations.items():
        w = max(0.01, float(w_map.get(k, 1.0)))
        ratios.append(max(0.0, float(val)) / w)
    s = sum(ratios)
    sq = sum(r * r for r in ratios)
    n = len(ratios)
    index = ((s * s) / (n * sq)) if sq > 0 else 1.0
    label = "fair" if index >= 0.9 else ("moderate" if index >= 0.7 else "skewed")
    return {"jains_index": round(index, 4), "tenant_count": n, "status": label}


def _summarize_dispatch(algorithm: str, dispatch: list[dict[str, Any]], weights: dict[str, float]) -> dict[str, Any]:
    by_tenant_work: dict[str, float] = {}
    by_tenant_waits: dict[str, list[float]] = {}
    for row in dispatch:
        t = row["tenant"]
        by_tenant_work[t] = by_tenant_work.get(t, 0.0) + row["size"]
        by_tenant_waits.setdefault(t, []).append(row["wait"])

    per_tenant: dict[str, dict[str, Any]] = {}
    for t in sorted(by_tenant_work):
        ws = sorted(by_tenant_waits[t])
        per_tenant[t] = {
            "count": len(ws),
            "total_size": round(by_tenant_work[t], 3),
            "wait_p50": round(_percentile(ws, 50), 3),
            "wait_p95": round(_percentile(ws, 95), 3),
            "max_wait": round(max(ws), 3),
        }

    all_waits = sorted(row["wait"] for row in dispatch)
    jain = compute_jains_index(by_tenant_work, weights)
    return {
        "algorithm": algorithm,
        "job_count": len(dispatch),
        "jains_index": jain["jains_index"],
        "overall_max_wait": round(max(all_waits) if all_waits else 0.0, 3),
        "overall_p95_wait": round(_percentile(all_waits, 95), 3),
        "per_tenant": per_tenant,
        "dispatch": dispatch,
    }


def simulate_drr(
    jobs: list[dict[str, Any]],
    weights: dict[str, float] | None = None,
    base_quantum: float = 10.0,
) -> dict[str, Any]:
    """Simulate Deficit Round-Robin scheduling across weighted tenant queues."""
    if base_quantum <= 0:
        raise ValueError("base_quantum must be > 0")
    norm = _normalize_jobs(jobs)
    w_map = weights or {}
    queues: dict[str, deque[dict[str, Any]]] = {}
    for job in sorted(norm, key=lambda x: (x["arrival"], x["id"])):
        queues.setdefault(job["tenant"], deque()).append(job)

    tenant_order = sorted(queues.keys())
    deficit = {t: 0.0 for t in tenant_order}
    clock = min(j["arrival"] for j in norm)
    dispatch: list[dict[str, Any]] = []

    while any(queues[t] for t in tenant_order):
        progressed = False
        for t in tenant_order:
            q = queues[t]
            if not q:
                deficit[t] = 0.0
                continue
            weight = max(0.1, float(w_map.get(t, 1.0)))
            deficit[t] += base_quantum * weight
            while q and q[0]["size"] <= deficit[t]:
                job = q.popleft()
                deficit[t] -= job["size"]
                start_t = max(clock, job["arrival"])
                wait = max(0.0, start_t - job["arrival"])
                clock = start_t + job["size"]
                progressed = True
                dispatch.append({
                    "id": job["id"],
                    "tenant": t,
                    "size": job["size"],
                    "start": round(start_t, 3),
                    "finish": round(clock, 3),
                    "wait": round(wait, 3),
                })
        if not progressed:
            # Ensure progress even if base_quantum is smaller than every head job.
            continue

    return _summarize_dispatch("drr", dispatch, w_map)


def simulate_wfq(jobs: list[dict[str, Any]], weights: dict[str, float] | None = None) -> dict[str, Any]:
    """Simulate Weighted Fair Queueing using virtual finish-time tags."""
    norm = _normalize_jobs(jobs)
    w_map = weights or {}
    last_finish: dict[str, float] = {}
    tagged: list[tuple[float, float, str, dict[str, Any]]] = []

    for job in sorted(norm, key=lambda x: (x["arrival"], x["id"])):
        t = job["tenant"]
        weight = max(0.1, float(w_map.get(t, 1.0)))
        start_tag = max(job["arrival"], last_finish.get(t, 0.0))
        finish_tag = start_tag + (job["size"] / weight)
        last_finish[t] = finish_tag
        tagged.append((finish_tag, job["arrival"], job["id"], job))

    tagged.sort(key=lambda item: (item[0], item[1], item[2]))
    clock = min(j["arrival"] for j in norm)
    dispatch: list[dict[str, Any]] = []
    for finish_tag, _, _, job in tagged:
        start_t = max(clock, job["arrival"])
        wait = max(0.0, start_t - job["arrival"])
        clock = start_t + job["size"]
        dispatch.append({
            "id": job["id"],
            "tenant": job["tenant"],
            "size": job["size"],
            "virtual_finish": round(finish_tag, 3),
            "start": round(start_t, 3),
            "finish": round(clock, 3),
            "wait": round(wait, 3),
        })
    return _summarize_dispatch("wfq", dispatch, w_map)


def detect_starvation(
    dispatch: list[dict[str, Any]],
    max_wait_threshold: float = 50.0,
    hoard_share_pct: float = 70.0,
) -> dict[str, Any]:
    """Flag starving and hoarding tenant classes from a dispatch trace."""
    if not isinstance(dispatch, list) or not dispatch:
        raise ValueError("dispatch must be a non-empty list")
    total_size = sum(float(r.get("size", 1.0)) for r in dispatch)
    by_t_size: dict[str, float] = {}
    by_t_max_wait: dict[str, float] = {}
    for r in dispatch:
        t = str(r.get("tenant", "default"))
        by_t_size[t] = by_t_size.get(t, 0.0) + float(r.get("size", 1.0))
        by_t_max_wait[t] = max(by_t_max_wait.get(t, 0.0), float(r.get("wait", 0.0)))

    starving = [
        {"tenant": t, "max_wait": round(w, 3)}
        for t, w in sorted(by_t_max_wait.items())
        if w > max_wait_threshold
    ]
    hoarding = [
        {"tenant": t, "share_pct": round(sz / total_size * 100.0, 2)}
        for t, sz in sorted(by_t_size.items())
        if total_size > 0 and (sz / total_size * 100.0) >= hoard_share_pct
    ]
    return {
        "has_starvation": bool(starving),
        "has_hoarding": bool(hoarding),
        "starving_tenants": starving,
        "hoarding_tenants": hoarding,
    }


def compare_schedulers(
    jobs: list[dict[str, Any]],
    weights: dict[str, float] | None = None,
    base_quantum: float = 10.0,
) -> dict[str, Any]:
    """Compare strict priority, DRR, and WFQ on an identical workload."""
    norm = _normalize_jobs(jobs)
    w_map = weights or {}
    # Strict priority baseline: higher priority / weight first.
    ordered_sp = sorted(norm, key=lambda j: (-j["priority"], -float(w_map.get(j["tenant"], 1.0)), j["arrival"], j["id"]))
    clock = min(j["arrival"] for j in norm)
    sp_dispatch: list[dict[str, Any]] = []
    for j in ordered_sp:
        st = max(clock, j["arrival"])
        wait = max(0.0, st - j["arrival"])
        clock = st + j["size"]
        sp_dispatch.append({"id": j["id"], "tenant": j["tenant"], "size": j["size"], "start": round(st, 3), "finish": round(clock, 3), "wait": round(wait, 3)})
    sp = _summarize_dispatch("strict_priority", sp_dispatch, w_map)
    drr = simulate_drr(jobs, weights=w_map, base_quantum=base_quantum)
    wfq = simulate_wfq(jobs, weights=w_map)

    summary = [
        {"algorithm": r["algorithm"], "jains_index": r["jains_index"], "overall_max_wait": r["overall_max_wait"], "overall_p95_wait": r["overall_p95_wait"]}
        for r in (sp, drr, wfq)
    ]
    best = min(summary, key=lambda r: r["overall_max_wait"])["algorithm"]
    return {"lowest_max_wait_algorithm": best, "results": summary}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "simulate_drr":
            result = simulate_drr(args["jobs"], args.get("weights"), float(args.get("base_quantum", 10.0)))
        elif tool_name == "simulate_wfq":
            result = simulate_wfq(args["jobs"], args.get("weights"))
        elif tool_name == "compute_jains_index":
            result = compute_jains_index(args["allocations"], args.get("weights"))
        elif tool_name == "detect_starvation":
            result = detect_starvation(
                args["dispatch"],
                float(args.get("max_wait_threshold", 50.0)),
                float(args.get("hoard_share_pct", 70.0)),
            )
        elif tool_name == "compare_schedulers":
            result = compare_schedulers(args["jobs"], args.get("weights"), float(args.get("base_quantum", 10.0)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="WFQ and DRR queue scheduler simulator")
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
