"""Declarative cron job orchestrator with dependencies, backoff, and ledger."""

from __future__ import annotations

import argparse
import heapq
import json
import random
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

PLUGIN_ID = "superai-cron-job-orchestr"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "schedule_plan",
        "description": "Resolve cron job dependency tags, detect cycles, and build an ordered execution plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of job specs with id, cron, tags, depends_on, max_retries.",
                },
                "now": {"type": "string", "description": "ISO-8601 reference timestamp."},
                "due_only": {"type": "boolean", "default": False},
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "compute_backoff",
        "description": "Compute exponential backoff delays with optional deterministic jitter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attempts": {"type": "integer", "minimum": 1, "maximum": 30, "default": 4},
                "base_seconds": {"type": "number", "minimum": 0.01, "default": 1.0},
                "cap_seconds": {"type": "number", "minimum": 0.01, "default": 60.0},
                "jitter_ratio": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.2},
                "seed": {"type": "integer"},
            },
        },
    },
    {
        "name": "record_run",
        "description": "Record a job execution entry into a run ledger and compute retry guidance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger": {"type": "array", "items": {"type": "object"}, "default": []},
                "entry": {"type": "object"},
            },
            "required": ["entry"],
        },
    },
    {
        "name": "match_cron",
        "description": "Check if a 5-field cron expression matches a timestamp and list upcoming run times.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expr": {"type": "string"},
                "timestamp": {"type": "string"},
                "count": {"type": "integer", "minimum": 1, "maximum": 20, "default": 3},
            },
            "required": ["expr", "timestamp"],
        },
    },
]

_FIELD_RANGES = (
    ("minute", 0, 59),
    ("hour", 0, 23),
    ("day", 1, 31),
    ("month", 1, 12),
    ("weekday", 0, 6),  # 0=Sunday .. 6=Saturday
)


def _parse_field(token: str, min_val: int, max_val: int, name: str) -> set[int]:
    values: set[int] = set()
    parts = token.split(",")
    for raw_part in parts:
        part = raw_part.strip()
        if not part:
            raise ValueError(f"Empty token in cron {name} field: {token!r}")
        if "/" in part:
            range_str, step_str = part.split("/", 1)
            step = int(step_str)
            if step <= 0:
                raise ValueError(f"Cron {name} step must be positive: {part!r}")
        else:
            range_str, step = part, 1

        if range_str == "*":
            start, end = min_val, max_val
        elif "-" in range_str:
            lo_s, hi_s = range_str.split("-", 1)
            start, end = int(lo_s), int(hi_s)
        else:
            val = int(range_str)
            start = end = 0 if (name == "weekday" and val == 7) else val
            if "/" in part:
                end = max_val

        if name == "weekday" and end == 7:
            end = 6
            values.add(0)
        if start < min_val or end > max_val or start > end:
            raise ValueError(f"Cron {name} value out of range [{min_val}..{max_val}]: {part!r}")
        values.update(range(start, end + 1, step))
    if not values:
        raise ValueError(f"Cron {name} resolved to empty set: {token!r}")
    return values


def parse_cron(expr: str) -> tuple[set[int], set[int], set[int], set[int], set[int]]:
    fields = expr.strip().split()
    if len(fields) != 5:
        raise ValueError(f"Expected 5-field cron expression, got {len(fields)}: {expr!r}")
    parsed = tuple(
        _parse_field(tok, lo, hi, name)
        for tok, (name, lo, hi) in zip(fields, _FIELD_RANGES)
    )
    return parsed  # type: ignore[return-value]


def _parse_iso(ts: str | None) -> datetime:
    if not ts:
        return datetime.now(timezone.utc).replace(second=0, microsecond=0)
    normalized = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def cron_matches(expr: str, dt: datetime) -> bool:
    minutes, hours, days, months, weekdays = parse_cron(expr)
    cron_weekday = (dt.weekday() + 1) % 7  # Python Monday=0 -> Cron Sunday=0
    return (
        dt.minute in minutes
        and dt.hour in hours
        and dt.day in days
        and dt.month in months
        and cron_weekday in weekdays
    )


def next_run_times(expr: str, after: datetime, count: int = 3, max_minutes: int = 527040) -> list[str]:
    parsed = parse_cron(expr)
    minutes, hours, days, months, weekdays = parsed
    cursor = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    hits: list[str] = []
    checked = 0
    while len(hits) < count and checked < max_minutes:
        checked += 1
        cron_weekday = (cursor.weekday() + 1) % 7
        if (
            cursor.month in months
            and cursor.day in days
            and cron_weekday in weekdays
            and cursor.hour in hours
            and cursor.minute in minutes
        ):
            hits.append(cursor.isoformat())
        cursor += timedelta(minutes=1)
    return hits


def compute_backoff_schedule(
    attempts: int = 4,
    base_seconds: float = 1.0,
    cap_seconds: float = 60.0,
    jitter_ratio: float = 0.2,
    seed: int | None = None,
) -> list[dict[str, float | int]]:
    if attempts < 1 or attempts > 30:
        raise ValueError("attempts must be between 1 and 30")
    if base_seconds <= 0 or cap_seconds <= 0:
        raise ValueError("base_seconds and cap_seconds must be positive")
    if not 0.0 <= jitter_ratio <= 1.0:
        raise ValueError("jitter_ratio must be in [0.0, 1.0]")
    rng = random.Random(seed)
    rows: list[dict[str, float | int]] = []
    for attempt in range(1, attempts + 1):
        raw_delay = min(cap_seconds, base_seconds * (2 ** (attempt - 1)))
        spread = raw_delay * jitter_ratio
        jitter = rng.uniform(-spread, spread) if spread > 0 else 0.0
        delay = round(max(0.0, min(cap_seconds, raw_delay + jitter)), 4)
        rows.append(
            {
                "attempt": attempt,
                "base_delay": round(raw_delay, 4),
                "jitter_min": round(max(0.0, raw_delay - spread), 4),
                "jitter_max": round(min(cap_seconds, raw_delay + spread), 4),
                "delay_seconds": delay,
            }
        )
    return rows


def build_schedule_plan(
    jobs: list[dict[str, Any]],
    now_iso: str | None = None,
    due_only: bool = False,
) -> dict[str, Any]:
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("jobs must be a non-empty list")
    now_dt = _parse_iso(now_iso)
    by_id: dict[str, dict[str, Any]] = {}
    tag_providers: dict[str, list[str]] = defaultdict(list)

    for raw in jobs:
        job_id = str(raw.get("id", "")).strip()
        if not job_id:
            raise ValueError("Each job must have a non-empty id")
        if job_id in by_id:
            raise ValueError(f"Duplicate job id: {job_id}")
        cron_expr = str(raw.get("cron", "* * * * *"))
        is_due = cron_matches(cron_expr, now_dt)
        upcoming = next_run_times(cron_expr, now_dt, count=1)
        tags = [str(t) for t in raw.get("tags", [])]
        deps = [str(d) for d in raw.get("depends_on", [])]
        by_id[job_id] = {
            "id": job_id,
            "cron": cron_expr,
            "tags": tags,
            "depends_on": deps,
            "priority": int(raw.get("priority", 100)),
            "max_retries": max(0, int(raw.get("max_retries", 3))),
            "due": is_due,
            "next_run": upcoming[0] if upcoming else None,
        }
        for tag in tags:
            tag_providers[tag].append(job_id)

    adj: dict[str, set[str]] = defaultdict(set)
    indegree: dict[str, int] = {jid: 0 for jid in by_id}
    missing_deps: list[dict[str, str]] = []

    for jid, info in by_id.items():
        upstream_ids: set[str] = set()
        for dep in info["depends_on"]:
            if dep in by_id:
                upstream_ids.add(dep)
            elif dep in tag_providers:
                upstream_ids.update(tag_providers[dep])
            else:
                missing_deps.append({"job": jid, "missing": dep})
        for up in upstream_ids:
            if up == jid:
                raise ValueError(f"Self-dependency detected on job {jid!r}")
            if jid not in adj[up]:
                adj[up].add(jid)
                indegree[jid] += 1

    if missing_deps:
        raise ValueError(f"Unresolved dependencies: {missing_deps}")

    heap: list[tuple[int, str]] = [
        (by_id[jid]["priority"], jid) for jid, deg in indegree.items() if deg == 0
    ]
    heapq.heapify(heap)
    ordered: list[dict[str, Any]] = []
    while heap:
        _, current = heapq.heappop(heap)
        ordered.append(by_id[current])
        for nxt in sorted(adj[current]):
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                heapq.heappush(heap, (by_id[nxt]["priority"], nxt))

    if len(ordered) != len(by_id):
        cycle_nodes = sorted(jid for jid, deg in indegree.items() if deg > 0)
        raise ValueError(f"Cyclic dependency detected among jobs: {cycle_nodes}")

    if due_only:
        ordered = [item for item in ordered if item["due"]]

    return {
        "reference_time": now_dt.isoformat(),
        "total_jobs": len(by_id),
        "selected_jobs": len(ordered),
        "execution_order": [item["id"] for item in ordered],
        "plan": ordered,
    }


def record_run_entry(ledger: list[dict[str, Any]], entry: dict[str, Any]) -> dict[str, Any]:
    job_id = str(entry.get("job_id", "")).strip()
    if not job_id:
        raise ValueError("entry.job_id is required")
    status = str(entry.get("status", "")).lower()
    if status not in {"success", "failed", "skipped", "running"}:
        raise ValueError(f"Invalid run status: {status!r}")
    attempt = max(1, int(entry.get("attempt", 1)))
    max_retries = max(0, int(entry.get("max_retries", 3)))
    duration_ms = max(0, int(entry.get("duration_ms", 0)))
    recorded_at = _parse_iso(entry.get("timestamp")).isoformat()

    retry_after_seconds: float | None = None
    should_retry = False
    if status == "failed" and attempt <= max_retries:
        should_retry = True
        sched = compute_backoff_schedule(
            attempts=attempt,
            base_seconds=float(entry.get("base_seconds", 1.0)),
            cap_seconds=float(entry.get("cap_seconds", 60.0)),
            jitter_ratio=float(entry.get("jitter_ratio", 0.1)),
            seed=entry.get("seed"),
        )
        retry_after_seconds = float(sched[-1]["delay_seconds"])

    record = {
        "run_id": f"{job_id}-a{attempt}-{len(ledger) + 1}",
        "job_id": job_id,
        "status": status,
        "attempt": attempt,
        "duration_ms": duration_ms,
        "timestamp": recorded_at,
        "message": str(entry.get("message", "")),
        "should_retry": should_retry,
        "retry_after_seconds": retry_after_seconds,
    }
    updated = list(ledger) + [record]
    summary = {
        "total": len(updated),
        "success": sum(1 for r in updated if r.get("status") == "success"),
        "failed": sum(1 for r in updated if r.get("status") == "failed"),
        "skipped": sum(1 for r in updated if r.get("status") == "skipped"),
    }
    return {"record": record, "ledger": updated, "summary": summary}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "schedule_plan":
            result = build_schedule_plan(
                jobs=args.get("jobs", []),
                now_iso=args.get("now"),
                due_only=bool(args.get("due_only", False)),
            )
            return {"ok": True, "result": result}
        if tool_name == "compute_backoff":
            schedule = compute_backoff_schedule(
                attempts=int(args.get("attempts", 4)),
                base_seconds=float(args.get("base_seconds", 1.0)),
                cap_seconds=float(args.get("cap_seconds", 60.0)),
                jitter_ratio=float(args.get("jitter_ratio", 0.2)),
                seed=args.get("seed"),
            )
            return {"ok": True, "result": {"schedule": schedule}}
        if tool_name == "record_run":
            result = record_run_entry(args.get("ledger", []), args.get("entry", {}))
            return {"ok": True, "result": result}
        if tool_name == "match_cron":
            expr = str(args.get("expr", ""))
            dt = _parse_iso(args.get("timestamp"))
            count = int(args.get("count", 3))
            if count < 1 or count > 20:
                raise ValueError("count must be between 1 and 20")
            return {
                "ok": True,
                "result": {
                    "expr": expr,
                    "timestamp": dt.isoformat(),
                    "matches": cron_matches(expr, dt),
                    "next_runs": next_run_times(expr, dt, count=count),
                },
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cron Job Orchestrator plugin CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
