"""Pure-stdlib semaphore, barrier, and RWLock interleaving simulator."""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-workflow-mutex-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_semaphore",
        "description": "Simulate bounded semaphore permit acquisitions and wait-queue timeline.",
        "input_schema": {
            "type": "object",
            "required": ["permits", "requests"],
            "properties": {
                "permits": {"type": "integer"},
                "requests": {"type": "array"},
                "max_wait_limit": {"type": "number"},
            },
        },
    },
    {
        "name": "simulate_rwlock",
        "description": "Simulate reader-writer lock policies and detect reader/writer starvation.",
        "input_schema": {
            "type": "object",
            "required": ["requests"],
            "properties": {
                "requests": {"type": "array"},
                "policy": {"type": "string"},
                "starvation_threshold": {"type": "number"},
            },
        },
    },
    {
        "name": "simulate_barrier",
        "description": "Simulate multi-party barrier arrivals, straggler skew, and release waves.",
        "input_schema": {
            "type": "object",
            "required": ["parties", "arrivals"],
            "properties": {
                "parties": {"type": "integer"},
                "arrivals": {"type": "array"},
                "timeout": {"type": "number"},
            },
        },
    },
    {
        "name": "verify_lock_order",
        "description": "Check task lock-acquisition sequences for inversions and propose a safe order.",
        "input_schema": {
            "type": "object",
            "required": ["tasks"],
            "properties": {
                "tasks": {"type": "array"},
            },
        },
    },
    {
        "name": "audit_sync_policy",
        "description": "Audit synchronization primitive policy definitions for fairness and safety risks.",
        "input_schema": {
            "type": "object",
            "required": ["policy"],
            "properties": {
                "policy": {"type": "object"},
            },
        },
    },
]


def _norm_requests(raw_list: Any, require_mode: bool = False) -> list[dict[str, Any]]:
    if not isinstance(raw_list, list) or not raw_list:
        raise ValueError("requests must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_list):
        if not isinstance(raw, dict):
            raise ValueError(f"requests[{idx}] must be an object")
        tid = str(raw.get("id", f"t{idx}"))
        arrival = float(raw.get("arrival", 0.0))
        duration = float(raw.get("duration", 1.0))
        permits = max(1, int(raw.get("permits", 1)))
        if arrival < 0.0 or duration <= 0.0:
            raise ValueError(f"requests[{idx}] requires arrival >= 0 and duration > 0")
        mode = str(raw.get("mode", "read")).lower()
        if require_mode and mode not in {"read", "write"}:
            raise ValueError(f"requests[{idx}].mode must be read or write")
        out.append({"id": tid, "arrival": arrival, "duration": duration, "permits": permits, "mode": mode, "seq": idx})
    out.sort(key=lambda r: (r["arrival"], r["seq"]))
    return out


def simulate_semaphore(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate a counting semaphore with FIFO waiting."""
    permits = int(args.get("permits", 0))
    if permits < 1:
        raise ValueError("permits must be >= 1")
    requests = _norm_requests(args.get("requests"))
    max_wait_limit = args.get("max_wait_limit")

    active: list[tuple[float, int, str]] = []  # (end_time, held_permits, id)
    pending: deque[dict[str, Any]] = deque()
    available = permits
    timeline: list[dict[str, Any]] = []
    idx = 0
    now = 0.0
    busy_permit_time = 0.0
    timed_out = 0

    while idx < len(requests) or pending or active:
        next_arrival = requests[idx]["arrival"] if idx < len(requests) else float("inf")
        next_release = min((a[0] for a in active), default=float("inf"))
        now = min(next_arrival, next_release)

        # Release finished holders first.
        still_active: list[tuple[float, int, str]] = []
        for end_t, held, tid in active:
            if end_t <= now + 1e-9:
                available += held
            else:
                still_active.append((end_t, held, tid))
        active = still_active

        # Enqueue new arrivals.
        while idx < len(requests) and requests[idx]["arrival"] <= now + 1e-9:
            pending.append(requests[idx])
            idx += 1

        # Grant pending requests in FIFO order while head fits.
        while pending:
            head = pending[0]
            if head["permits"] > permits:
                raise ValueError(f"request {head['id']} asks for more permits ({head['permits']}) than capacity ({permits})")
            wait = now - head["arrival"]
            if max_wait_limit is not None and wait > float(max_wait_limit):
                pending.popleft()
                timed_out += 1
                timeline.append({"id": head["id"], "status": "timeout", "arrival": head["arrival"], "wait": round(wait, 3)})
                continue
            if head["permits"] <= available:
                pending.popleft()
                available -= head["permits"]
                end_t = now + head["duration"]
                active.append((end_t, head["permits"], head["id"]))
                busy_permit_time += head["duration"] * head["permits"]
                timeline.append(
                    {
                        "id": head["id"],
                        "status": "acquired",
                        "arrival": head["arrival"],
                        "start": round(now, 3),
                        "end": round(end_t, 3),
                        "wait": round(wait, 3),
                        "permits": head["permits"],
                    }
                )
            else:
                break

    makespan = max((e["end"] for e in timeline if e["status"] == "acquired"), default=0.0)
    waits = [e["wait"] for e in timeline]
    return {
        "permits": permits,
        "completed_count": sum(1 for e in timeline if e["status"] == "acquired"),
        "timeout_count": timed_out,
        "makespan": round(makespan, 3),
        "avg_wait": round(sum(waits) / len(waits), 3) if waits else 0.0,
        "max_wait": round(max(waits), 3) if waits else 0.0,
        "utilization": round(busy_permit_time / (makespan * permits), 4) if makespan > 0 else 0.0,
        "timeline": timeline,
    }


def simulate_rwlock(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate RWLock scheduling under reader_priority, writer_priority, or fair_fifo."""
    policy = str(args.get("policy", "fair_fifo")).lower()
    if policy not in {"reader_priority", "writer_priority", "fair_fifo"}:
        raise ValueError("policy must be reader_priority, writer_priority, or fair_fifo")
    starvation_thr = float(args.get("starvation_threshold", 5.0))
    requests = _norm_requests(args.get("requests"), require_mode=True)

    active_readers: list[tuple[float, str]] = []
    active_writer: tuple[float, str] | None = None
    waiting: list[dict[str, Any]] = []
    timeline: list[dict[str, Any]] = []
    idx = 0
    now = 0.0

    while idx < len(requests) or waiting or active_readers or active_writer is not None:
        next_arr = requests[idx]["arrival"] if idx < len(requests) else float("inf")
        next_r = min((r[0] for r in active_readers), default=float("inf"))
        next_w = active_writer[0] if active_writer is not None else float("inf")
        now = min(next_arr, next_r, next_w)

        active_readers = [(t, tid) for t, tid in active_readers if t > now + 1e-9]
        if active_writer is not None and active_writer[0] <= now + 1e-9:
            active_writer = None

        while idx < len(requests) and requests[idx]["arrival"] <= now + 1e-9:
            waiting.append(requests[idx])
            idx += 1

        # Grant according to policy.
        progressed = True
        while progressed and waiting:
            progressed = False
            if policy == "fair_fifo":
                head = waiting[0]
                if head["mode"] == "write" and not active_readers and active_writer is None:
                    waiting.pop(0)
                    end_t = now + head["duration"]
                    active_writer = (end_t, head["id"])
                    timeline.append({"id": head["id"], "mode": "write", "start": round(now, 3), "end": round(end_t, 3), "wait": round(now - head["arrival"], 3)})
                    progressed = True
                elif head["mode"] == "read" and active_writer is None:
                    waiting.pop(0)
                    end_t = now + head["duration"]
                    active_readers.append((end_t, head["id"]))
                    timeline.append({"id": head["id"], "mode": "read", "start": round(now, 3), "end": round(end_t, 3), "wait": round(now - head["arrival"], 3)})
                    progressed = True
            elif policy == "writer_priority":
                w_idx = next((i for i, r in enumerate(waiting) if r["mode"] == "write"), None)
                if w_idx is not None:
                    if not active_readers and active_writer is None:
                        item = waiting.pop(w_idx)
                        end_t = now + item["duration"]
                        active_writer = (end_t, item["id"])
                        timeline.append({"id": item["id"], "mode": "write", "start": round(now, 3), "end": round(end_t, 3), "wait": round(now - item["arrival"], 3)})
                        progressed = True
                elif active_writer is None:
                    item = waiting.pop(0)
                    end_t = now + item["duration"]
                    active_readers.append((end_t, item["id"]))
                    timeline.append({"id": item["id"], "mode": "read", "start": round(now, 3), "end": round(end_t, 3), "wait": round(now - item["arrival"], 3)})
                    progressed = True
            else:  # reader_priority
                r_idx = next((i for i, r in enumerate(waiting) if r["mode"] == "read"), None)
                if r_idx is not None and active_writer is None:
                    item = waiting.pop(r_idx)
                    end_t = now + item["duration"]
                    active_readers.append((end_t, item["id"]))
                    timeline.append({"id": item["id"], "mode": "read", "start": round(now, 3), "end": round(end_t, 3), "wait": round(now - item["arrival"], 3)})
                    progressed = True
                elif not active_readers and active_writer is None:
                    item = waiting.pop(0)
                    end_t = now + item["duration"]
                    active_writer = (end_t, item["id"])
                    timeline.append({"id": item["id"], "mode": "write", "start": round(now, 3), "end": round(end_t, 3), "wait": round(now - item["arrival"], 3)})
                    progressed = True

    starved = [e["id"] for e in timeline if e["wait"] >= starvation_thr]
    reader_waits = [e["wait"] for e in timeline if e["mode"] == "read"]
    writer_waits = [e["wait"] for e in timeline if e["mode"] == "write"]
    return {
        "policy": policy,
        "completed_count": len(timeline),
        "max_wait": round(max((e["wait"] for e in timeline), default=0.0), 3),
        "avg_reader_wait": round(sum(reader_waits) / len(reader_waits), 3) if reader_waits else 0.0,
        "avg_writer_wait": round(sum(writer_waits) / len(writer_waits), 3) if writer_waits else 0.0,
        "starved_tasks": starved,
        "starvation_detected": len(starved) > 0,
        "timeline": timeline,
    }


def simulate_barrier(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate cyclic barrier releases given arrival timestamps."""
    parties = int(args.get("parties", 0))
    if parties < 1:
        raise ValueError("parties must be >= 1")
    arrivals_raw = args.get("arrivals")
    if not isinstance(arrivals_raw, list) or not arrivals_raw:
        raise ValueError("arrivals must be a non-empty list")
    timeout = args.get("timeout")

    ordered = sorted(float(t) for t in arrivals_raw)
    waves: list[dict[str, Any]] = []
    for wave_idx in range(0, len(ordered), parties):
        group = ordered[wave_idx : wave_idx + parties]
        if len(group) < parties:
            waves.append({"wave": wave_idx // parties, "status": "incomplete", "arrived": len(group), "missing": parties - len(group)})
            continue
        release_t = group[-1]
        skew = release_t - group[0]
        timed_out = timeout is not None and skew > float(timeout)
        waits = [round(release_t - t, 3) for t in group]
        waves.append(
            {
                "wave": wave_idx // parties,
                "status": "timeout_broken" if timed_out else "released",
                "first_arrival": round(group[0], 3),
                "release_time": round(release_t, 3),
                "arrival_skew": round(skew, 3),
                "avg_wait": round(sum(waits) / len(waits), 3),
            }
        )
    skews = [w["arrival_skew"] for w in waves if "arrival_skew" in w]
    return {
        "parties": parties,
        "wave_count": len(waves),
        "released_waves": sum(1 for w in waves if w["status"] == "released"),
        "broken_waves": sum(1 for w in waves if w["status"] == "timeout_broken"),
        "incomplete_waves": sum(1 for w in waves if w["status"] == "incomplete"),
        "max_skew": round(max(skews), 3) if skews else 0.0,
        "waves": waves,
    }


def verify_lock_order(args: dict[str, Any]) -> dict[str, Any]:
    """Check whether multi-lock tasks follow a consistent deadlock-free order."""
    tasks = args.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("tasks must be a non-empty list")
    edges: dict[str, set[str]] = {}
    inversions: list[dict[str, str]] = []
    pair_owner: dict[tuple[str, str], str] = {}

    for task in tasks:
        if not isinstance(task, dict) or not task.get("id"):
            raise ValueError("each task requires an id")
        tid = str(task["id"])
        locks = [str(lk) for lk in task.get("locks", [])]
        for i in range(len(locks)):
            edges.setdefault(locks[i], set())
            for j in range(i + 1, len(locks)):
                a, b = locks[i], locks[j]
                if a == b:
                    continue
                if (b, a) in pair_owner:
                    inversions.append({"lock_a": a, "lock_b": b, "task": tid, "conflicts_with": pair_owner[(b, a)]})
                pair_owner.setdefault((a, b), tid)
                edges[a].add(b)
                edges.setdefault(b, set())

    # Kahn topological sort to test global acyclic ordering.
    indeg = {k: 0 for k in edges}
    for src, targets in edges.items():
        for dst in targets:
            indeg[dst] += 1
    q = deque(sorted(k for k, d in indeg.items() if d == 0))
    order: list[str] = []
    while q:
        cur = q.popleft()
        order.append(cur)
        for dst in sorted(edges[cur]):
            indeg[dst] -= 1
            if indeg[dst] == 0:
                q.append(dst)

    deadlock_free = len(order) == len(edges) and not inversions
    return {
        "deadlock_free": deadlock_free,
        "inversion_count": len(inversions),
        "inversions": inversions,
        "recommended_order": order if deadlock_free else sorted(edges.keys()),
    }


def audit_sync_policy(args: dict[str, Any]) -> dict[str, Any]:
    """Audit synchronization primitive settings for starvation and timeout gaps."""
    policy = args.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    findings: list[dict[str, str]] = []
    score = 100
    kind = str(policy.get("kind", "rwlock")).lower()

    if not policy.get("timeout_enabled", False):
        findings.append({"severity": "high", "issue": "no_acquire_timeout", "detail": "unbounded wait risks permanent hang"})
        score -= 28
    if kind == "rwlock" and str(policy.get("mode", "fair_fifo")).lower() != "fair_fifo":
        findings.append({"severity": "medium", "issue": "unfair_rwlock_mode", "detail": "non-FIFO priority can starve opposite lock holders"})
        score -= 18
    if kind == "semaphore" and int(policy.get("permits", 1)) <= 0:
        findings.append({"severity": "high", "issue": "invalid_permits", "detail": "permits must be >= 1"})
        score -= 35
    if kind == "barrier" and int(policy.get("parties", 1)) > 64:
        findings.append({"severity": "medium", "issue": "large_barrier_fan_in", "detail": "barrier > 64 parties amplifies tail stragglers"})
        score -= 15
    if not policy.get("reentrant_guard", True):
        findings.append({"severity": "medium", "issue": "reentrancy_hazard", "detail": "missing reentrancy guard risks self-deadlock"})
        score -= 15

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "simulate_semaphore": simulate_semaphore,
    "simulate_rwlock": simulate_rwlock,
    "simulate_barrier": simulate_barrier,
    "verify_lock_order": verify_lock_order,
    "audit_sync_policy": audit_sync_policy,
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
