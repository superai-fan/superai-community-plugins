"""Pure-stdlib historical data-backfill partitioning, ETA, checkpoint, and contention planner."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Any

PLUGIN_ID = "superai-batch-backfill-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "slice_partitions",
        "description": "Slice a date range or integer ID range into deterministic backfill partitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["date", "id"]},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "chunk_days": {"type": "integer", "minimum": 1},
                "start_id": {"type": "integer"},
                "end_id": {"type": "integer"},
                "chunk_size": {"type": "integer", "minimum": 1},
                "rows_per_day": {"type": "integer", "minimum": 0},
            },
            "required": ["mode"],
        },
    },
    {
        "name": "estimate_catchup_eta",
        "description": "Calculate throttled catch-up ETA and live-traffic contention status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_rows": {"type": "integer", "minimum": 1},
                "throttle_rps": {"type": "number", "minimum": 0.1},
                "live_rps": {"type": "number", "minimum": 0},
                "db_max_rps": {"type": "number", "minimum": 0.1},
                "start_iso": {"type": "string"},
            },
            "required": ["total_rows", "throttle_rps"],
        },
    },
    {
        "name": "plan_checkpoints",
        "description": "Generate resumable checkpoint milestones and max rework stats across partitions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "partitions": {"type": "array", "items": {"type": "object"}},
                "checkpoint_every": {"type": "integer", "minimum": 1},
            },
            "required": ["partitions"],
        },
    },
    {
        "name": "estimate_backfill_cost",
        "description": "Estimate compute, I/O, and retry cost for executing a backfill.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_rows": {"type": "integer", "minimum": 1},
                "throttle_rps": {"type": "number", "minimum": 0.1},
                "compute_cost_per_hour": {"type": "number", "minimum": 0},
                "io_cost_per_million": {"type": "number", "minimum": 0},
                "retry_overhead_pct": {"type": "number", "minimum": 0, "maximum": 100},
            },
            "required": ["total_rows", "throttle_rps"],
        },
    },
    {
        "name": "audit_backfill_plan",
        "description": "Audit a backfill configuration for contention, missing throttle, or checkpoint risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan": {"type": "object"},
            },
            "required": ["plan"],
        },
    },
]


def slice_partitions(
    mode: str,
    start_date: str | None = None,
    end_date: str | None = None,
    chunk_days: int = 7,
    start_id: int | None = None,
    end_id: int | None = None,
    chunk_size: int = 10000,
    rows_per_day: int = 10000,
) -> dict[str, Any]:
    """Slice a date range or integer ID range into backfill partitions."""
    partitions: list[dict[str, Any]] = []
    if mode == "date":
        if not start_date or not end_date:
            raise ValueError("start_date and end_date are required for mode='date'")
        if chunk_days < 1:
            raise ValueError("chunk_days must be >= 1")
        cur = date.fromisoformat(start_date.strip())
        end = date.fromisoformat(end_date.strip())
        if end < cur:
            raise ValueError("end_date must be >= start_date")
        while cur <= end:
            chunk_end = min(end, cur + timedelta(days=chunk_days - 1))
            span = (chunk_end - cur).days + 1
            partitions.append({
                "partition_index": len(partitions),
                "start": cur.isoformat(),
                "end": chunk_end.isoformat(),
                "days": span,
                "estimated_rows": span * rows_per_day,
            })
            cur = chunk_end + timedelta(days=1)
    elif mode == "id":
        if start_id is None or end_id is None:
            raise ValueError("start_id and end_id are required for mode='id'")
        if chunk_size < 1 or end_id < start_id:
            raise ValueError("invalid chunk_size or ID range")
        cur_id = int(start_id)
        hi_id = int(end_id)
        while cur_id <= hi_id:
            chunk_end_id = min(hi_id, cur_id + chunk_size - 1)
            partitions.append({
                "partition_index": len(partitions),
                "start": cur_id,
                "end": chunk_end_id,
                "estimated_rows": chunk_end_id - cur_id + 1,
            })
            cur_id = chunk_end_id + 1
    else:
        raise ValueError("mode must be 'date' or 'id'")

    total_est = sum(p["estimated_rows"] for p in partitions)
    return {
        "mode": mode,
        "partition_count": len(partitions),
        "total_estimated_rows": total_est,
        "partitions": partitions,
    }


def estimate_catchup_eta(
    total_rows: int,
    throttle_rps: float,
    live_rps: float = 0.0,
    db_max_rps: float | None = None,
    start_iso: str | None = None,
) -> dict[str, Any]:
    """Calculate catch-up duration, completion timestamp, and live-traffic contention status."""
    if total_rows < 1 or throttle_rps <= 0 or live_rps < 0:
        raise ValueError("invalid total_rows, throttle_rps, or live_rps")
    eta_sec = total_rows / throttle_rps
    eta_hours = eta_sec / 3600.0
    combined_rps = live_rps + throttle_rps

    contention = "unknown"
    headroom_pct = None
    safe = True
    if db_max_rps is not None and db_max_rps > 0:
        headroom = db_max_rps - combined_rps
        headroom_pct = round(headroom / db_max_rps * 100.0, 2)
        if combined_rps >= db_max_rps:
            contention = "overloaded"
            safe = False
        elif headroom_pct < 20.0:
            contention = "tight"
        else:
            contention = "healthy"

    finish_iso = None
    if start_iso:
        raw = start_iso.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        finish_iso = (dt.astimezone(timezone.utc) + timedelta(seconds=eta_sec)).isoformat()

    return {
        "total_rows": total_rows,
        "throttle_rps": round(throttle_rps, 2),
        "combined_rps": round(combined_rps, 2),
        "eta_seconds": round(eta_sec, 2),
        "eta_hours": round(eta_hours, 4),
        "estimated_finish_iso": finish_iso,
        "headroom_pct": headroom_pct,
        "contention_status": contention,
        "safe_for_live_traffic": safe,
    }


def plan_checkpoints(partitions: list[dict[str, Any]], checkpoint_every: int = 1) -> dict[str, Any]:
    """Build resumable checkpoint milestones and worst-case rework estimates."""
    if not isinstance(partitions, list) or not partitions:
        raise ValueError("partitions must be a non-empty list")
    if checkpoint_every < 1:
        raise ValueError("checkpoint_every must be >= 1")

    checkpoints: list[dict[str, Any]] = []
    running_rows = 0
    window_rows = 0
    max_rework = 0

    for idx, p in enumerate(partitions, start=1):
        est = int(p.get("estimated_rows", 0))
        running_rows += est
        window_rows += est
        if idx % checkpoint_every == 0 or idx == len(partitions):
            checkpoints.append({
                "checkpoint_index": len(checkpoints),
                "after_partition": idx - 1,
                "cursor": p.get("end"),
                "cumulative_rows": running_rows,
            })
            max_rework = max(max_rework, window_rows)
            window_rows = 0

    return {
        "partition_count": len(partitions),
        "checkpoint_count": len(checkpoints),
        "checkpoint_every": checkpoint_every,
        "max_rework_rows_on_crash": max_rework,
        "checkpoints": checkpoints,
    }


def estimate_backfill_cost(
    total_rows: int,
    throttle_rps: float,
    compute_cost_per_hour: float = 0.50,
    io_cost_per_million: float = 1.25,
    retry_overhead_pct: float = 10.0,
) -> dict[str, Any]:
    """Forecast compute, I/O, and retry cost for a backfill job."""
    if total_rows < 1 or throttle_rps <= 0:
        raise ValueError("total_rows must be >= 1 and throttle_rps > 0")
    mult = 1.0 + (retry_overhead_pct / 100.0)
    hours = (total_rows / throttle_rps) / 3600.0 * mult
    compute_cost = hours * compute_cost_per_hour
    io_cost = (total_rows * mult / 1_000_000.0) * io_cost_per_million
    total_cost = compute_cost + io_cost
    return {
        "effective_hours": round(hours, 4),
        "compute_cost": round(compute_cost, 4),
        "io_cost": round(io_cost, 4),
        "total_estimated_cost": round(total_cost, 4),
    }


def audit_backfill_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Audit a backfill plan for throttling, contention, and durability risks."""
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "code": code, "message": message})

    throttle = float(plan.get("throttle_rps", 0) or 0)
    live = float(plan.get("live_rps", 0) or 0)
    db_max = float(plan.get("db_max_rps", 0) or 0)
    if throttle <= 0:
        add("high", "missing_throttle", "Set explicit throttle_rps to protect live databases/APIs.")
    elif db_max > 0 and (live + throttle) > db_max * 0.85:
        add("high", "excessive_live_contention", "Combined live + backfill RPS exceeds 85% of db_max_rps.")
    if not bool(plan.get("checkpoint_enabled", False)):
        add("high", "missing_checkpoint", "Enable durable checkpoints for safe resume after crashes.")
    if not bool(plan.get("idempotent_writes", False)):
        add("medium", "non_idempotent_writes", "Ensure backfill writes are idempotent to survive replays.")
    if not bool(plan.get("dry_run_tested", False)):
        add("low", "untested_dry_run", "Run a dry-run on one sample partition before full backfill.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {"score": score, "verdict": verdict, "finding_count": len(findings), "findings": findings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "slice_partitions":
            result = slice_partitions(
                mode=str(args["mode"]),
                start_date=args.get("start_date"),
                end_date=args.get("end_date"),
                chunk_days=int(args.get("chunk_days", 7)),
                start_id=int(args["start_id"]) if args.get("start_id") is not None else None,
                end_id=int(args["end_id"]) if args.get("end_id") is not None else None,
                chunk_size=int(args.get("chunk_size", 10000)),
                rows_per_day=int(args.get("rows_per_day", 10000)),
            )
        elif tool_name == "estimate_catchup_eta":
            result = estimate_catchup_eta(
                total_rows=int(args["total_rows"]),
                throttle_rps=float(args["throttle_rps"]),
                live_rps=float(args.get("live_rps", 0.0)),
                db_max_rps=float(args["db_max_rps"]) if args.get("db_max_rps") is not None else None,
                start_iso=args.get("start_iso"),
            )
        elif tool_name == "plan_checkpoints":
            result = plan_checkpoints(args["partitions"], int(args.get("checkpoint_every", 1)))
        elif tool_name == "estimate_backfill_cost":
            result = estimate_backfill_cost(
                total_rows=int(args["total_rows"]),
                throttle_rps=float(args["throttle_rps"]),
                compute_cost_per_hour=float(args.get("compute_cost_per_hour", 0.50)),
                io_cost_per_million=float(args.get("io_cost_per_million", 1.25)),
                retry_overhead_pct=float(args.get("retry_overhead_pct", 10.0)),
            )
        elif tool_name == "audit_backfill_plan":
            result = audit_backfill_plan(args["plan"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Historical data backfill planner")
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
