"""Distributed cron lock lease, overlap, and retry-storm auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-remote-cron-audit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_cron_locks",
        "description": "Audit distributed cron jobs for lock-TTL expiry, overlaps, skew, and retry storms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "simulate_lock_contention",
        "description": "Simulate cron ticks to count overlapping runs and lock-expiry events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "interval_s": {"type": "number"},
                "lock_ttl_s": {"type": "number"},
                "durations_s": {"type": "array", "items": {"type": "number"}},
                "clock_skew_s": {"type": "number"},
            },
            "required": ["interval_s", "lock_ttl_s", "durations_s"],
        },
    },
    {
        "name": "recommend_lease_settings",
        "description": "Compute safe lock TTL, heartbeat interval, and grace window from p99 runtime.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "p99_duration_s": {"type": "number"},
                "clock_skew_s": {"type": "number"},
                "safety_factor": {"type": "number"},
                "auto_renew": {"type": "boolean"},
            },
            "required": ["p99_duration_s"],
        },
    },
    {
        "name": "render_cron_audit_report",
        "description": "Generate a Markdown cron lock audit and recommended lease table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["jobs"],
        },
    },
]


def recommend_lease_settings(
    p99_duration_s: float,
    clock_skew_s: float = 2.0,
    safety_factor: float = 1.5,
    auto_renew: bool = False,
) -> dict[str, Any]:
    """Calculate recommended distributed lock TTL, heartbeat, and grace window."""
    if p99_duration_s <= 0 or clock_skew_s < 0 or safety_factor < 1.0:
        raise ValueError("Invalid lease tuning parameters")

    if auto_renew:
        lease_ttl = max(30, int(math.ceil(max(20.0, clock_skew_s * 4.0 + 15.0))))
        heartbeat = max(5, lease_ttl // 3)
    else:
        lease_ttl = int(math.ceil(p99_duration_s * safety_factor + clock_skew_s * 2.0))
        heartbeat = 0
    grace_window = max(5, int(math.ceil(clock_skew_s * 2.0 + 3.0)))
    return {
        "plugin_id": PLUGIN_ID,
        "auto_renew": bool(auto_renew),
        "recommended_lock_ttl_s": lease_ttl,
        "recommended_heartbeat_s": heartbeat,
        "recommended_grace_window_s": grace_window,
    }


def audit_cron_locks(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit distributed cron configurations for lease expiry and overlap risks."""
    if not isinstance(jobs, list):
        raise ValueError("jobs must be a list")

    findings: list[dict[str, str]] = []
    for idx, job in enumerate(jobs):
        if not isinstance(job, dict) or not job.get("id"):
            raise ValueError(f"jobs[{idx}] must include id")
        jid = str(job["id"]).strip()
        interval = float(job.get("interval_s", 0))
        p95 = float(job.get("p95_duration_s", 0))
        p99 = float(job.get("p99_duration_s", p95))
        ttl = float(job.get("lock_ttl_s", 0))
        skew = float(job.get("clock_skew_s", 2.0))
        retries = int(job.get("max_retries", 0))
        retry_delay = float(job.get("retry_delay_s", 5.0))
        auto_renew = bool(job.get("auto_renew", False))
        idempotent = bool(job.get("idempotent", False))
        replicas = int(job.get("replica_count", 2))
        owner = str(job.get("owner") or "").strip()

        if interval <= 0:
            raise ValueError(f"jobs[{idx}].interval_s must be > 0")
        if p99 < 0 or ttl <= 0:
            raise ValueError(f"jobs[{idx}] requires p99_duration_s >= 0 and lock_ttl_s > 0")

        effective_ttl = ttl - skew
        if not auto_renew and p99 >= effective_ttl:
            findings.append({
                "job_id": jid,
                "code": "CRN-001",
                "severity": "critical",
                "message": f"p99 runtime {p99:.1f}s can outlive effective lease TTL {effective_ttl:.1f}s.",
            })
        if p95 >= interval:
            findings.append({
                "job_id": jid,
                "code": "CRN-002",
                "severity": "high",
                "message": f"p95 runtime {p95:.1f}s >= schedule interval {interval:.1f}s (overlap risk).",
            })
        if not idempotent:
            findings.append({
                "job_id": jid,
                "code": "CRN-003",
                "severity": "high",
                "message": "Job marked non-idempotent; duplicate execution risks data corruption.",
            })
        if retries > 0 and retries * retry_delay >= interval:
            findings.append({
                "job_id": jid,
                "code": "CRN-004",
                "severity": "warning",
                "message": f"Retry span ({retries}x{retry_delay:.0f}s) reaches next tick interval {interval:.0f}s.",
            })
        if ttl <= skew * 2.0:
            findings.append({
                "job_id": jid,
                "code": "CRN-005",
                "severity": "high",
                "message": f"lock_ttl_s {ttl:.1f}s is too close to clock_skew_s {skew:.1f}s.",
            })
        if replicas < 2:
            findings.append({
                "job_id": jid,
                "code": "CRN-006",
                "severity": "warning",
                "message": "Single replica scheduler is a single point of failure.",
            })
        if not owner:
            findings.append({
                "job_id": jid,
                "code": "CRN-007",
                "severity": "warning",
                "message": "Missing job owner.",
            })

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    score = max(0, 100 - crit * 25 - high * 12 - warn * 5)
    return {
        "plugin_id": PLUGIN_ID,
        "job_count": len(jobs),
        "status": status,
        "score": score,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def simulate_lock_contention(
    interval_s: float,
    lock_ttl_s: float,
    durations_s: list[float],
    clock_skew_s: float = 0.0,
) -> dict[str, Any]:
    """Simulate sequential cron ticks to count overlapping runs and expired locks."""
    if interval_s <= 0 or lock_ttl_s <= 0 or not isinstance(durations_s, list) or not durations_s:
        raise ValueError("Invalid contention simulation inputs")
    if clock_skew_s < 0:
        raise ValueError("clock_skew_s must be >= 0")

    lock_lost = 0
    overlaps = 0
    active_until = 0.0
    events: list[dict[str, Any]] = []
    for tick, dur in enumerate(durations_s):
        start = tick * interval_s
        duration = max(0.0, float(dur))
        end = start + duration
        lease_end = start + max(0.0, lock_ttl_s - clock_skew_s)
        overlap = start < active_until
        expired_mid_run = end > lease_end
        if overlap:
            overlaps += 1
        if expired_mid_run:
            lock_lost += 1
        if overlap or expired_mid_run:
            events.append({
                "tick": tick,
                "start_s": round(start, 2),
                "duration_s": round(duration, 2),
                "overlap": overlap,
                "lock_lost": expired_mid_run,
            })
        active_until = max(active_until, end)

    return {
        "plugin_id": PLUGIN_ID,
        "tick_count": len(durations_s),
        "overlap_count": overlaps,
        "lock_lost_count": lock_lost,
        "events": events,
    }


def render_cron_audit_report(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate a Markdown distributed cron lock audit report."""
    audit = audit_cron_locks(jobs)
    lines = [
        "# Distributed Cron Lock Audit Report",
        f"- **Status**: `{audit['status']}` (score: `{audit['score']}/100`)",
        f"- **Jobs audited**: `{audit['job_count']}`",
        "",
        "| Job ID | Interval (s) | P99 (s) | Current TTL (s) | Recommended TTL (s) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for job in jobs:
        p99 = float(job.get("p99_duration_s", job.get("p95_duration_s", 0)))
        skew = float(job.get("clock_skew_s", 2.0))
        rec = recommend_lease_settings(max(1.0, p99), clock_skew_s=skew, auto_renew=bool(job.get("auto_renew", False)))
        lines.append(
            f"| {job['id']} | {job.get('interval_s', 0)} | {p99:.1f} | "
            f"{job.get('lock_ttl_s', 0)} | {rec['recommended_lock_ttl_s']} |"
        )
    return {
        "plugin_id": PLUGIN_ID,
        "status": audit["status"],
        "score": audit["score"],
        "markdown_report": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for remote-cron-audit."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_cron_locks":
        return audit_cron_locks(**args)
    if name == "simulate_lock_contention":
        return simulate_lock_contention(**args)
    if name == "recommend_lease_settings":
        return recommend_lease_settings(**args)
    if name == "render_cron_audit_report":
        return render_cron_audit_report(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Distributed cron lock and overlap auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
