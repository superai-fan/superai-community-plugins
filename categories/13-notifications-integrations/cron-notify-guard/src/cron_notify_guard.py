"""Scheduled Job Missed-Heartbeat Watchdog (superai-cron-notify-guard).

Pure Python 3.12 standard-library watchdog comparing expected 5-field cron
schedules against actual job heartbeat logs to detect missed runs, late starts,
failures, and overrun overlaps with severity-ranked escalation alerts.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-cron-notify-guard"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_expected_runs",
        "description": "Expand a 5-field cron expression over a UTC [window_start, window_end] range into expected run timestamps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cron": {"type": "string"},
                "window_start": {"type": "string"},
                "window_end": {"type": "string"},
                "max_runs": {"type": "integer", "minimum": 1, "maximum": 500, "default": 100},
            },
            "required": ["cron", "window_start", "window_end"],
        },
    },
    {
        "name": "audit_job_heartbeats",
        "description": "Compare expected cron runs against actual heartbeat logs to detect missed, late, failed, and overlapping runs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_name": {"type": "string"},
                "cron": {"type": "string"},
                "window_start": {"type": "string"},
                "window_end": {"type": "string"},
                "heartbeats": {"type": "array", "items": {"type": "object"}},
                "grace_minutes": {"type": "number", "minimum": 0, "default": 5.0},
            },
            "required": ["job_name", "cron", "window_start", "window_end", "heartbeats"],
        },
    },
    {
        "name": "build_escalation_alerts",
        "description": "Generate severity-ranked escalation notices from watchdog audits across multiple scheduled jobs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "window_start": {"type": "string"},
                "window_end": {"type": "string"},
            },
            "required": ["jobs", "window_start", "window_end"],
        },
    },
    {
        "name": "summarize_job_reliability",
        "description": "Compute schedule adherence, on-time rate, failure count, and average runtime per job.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "window_start": {"type": "string"},
                "window_end": {"type": "string"},
            },
            "required": ["jobs", "window_start", "window_end"],
        },
    },
]


def _parse_iso_utc(raw: str, field_name: str = "timestamp") -> datetime:
    text = str(raw or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 {field_name}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_cron_field(token: str, min_val: int, max_val: int) -> set[int]:
    values: set[int] = set()
    for part in token.split(","):
        seg = part.strip()
        if not seg:
            raise ValueError(f"Empty segment in cron field {token!r}")
        step = 1
        if "/" in seg:
            seg, step_s = seg.split("/", 1)
            step = int(step_s)
            if step <= 0:
                raise ValueError(f"Cron step must be positive in {token!r}")
        if seg == "*":
            start, end = min_val, max_val
        elif "-" in seg:
            a, b = seg.split("-", 1)
            start, end = int(a), int(b)
        else:
            start = end = int(seg)
        if start < min_val or end > max_val or start > end:
            raise ValueError(f"Cron value out of range [{min_val}..{max_val}] in {token!r}")
        for val in range(start, end + 1, step):
            values.add(val)
    return values


def compute_expected_runs(
    cron: str,
    window_start: str,
    window_end: str,
    max_runs: int = 100,
) -> dict[str, Any]:
    """Expand a 5-field cron expression across [window_start, window_end]."""
    fields = str(cron or "").strip().split()
    if len(fields) != 5:
        raise ValueError(f"Cron expression must have 5 fields, got {len(fields)}: {cron!r}")
    cap = int(max_runs)
    if cap < 1 or cap > 500:
        raise ValueError("max_runs must be between 1 and 500")

    minutes = _parse_cron_field(fields[0], 0, 59)
    hours = _parse_cron_field(fields[1], 0, 23)
    doms = _parse_cron_field(fields[2], 1, 31)
    months = _parse_cron_field(fields[3], 1, 12)
    dows = _parse_cron_field(fields[4], 0, 6)

    start_dt = _parse_iso_utc(window_start, "window_start").replace(second=0, microsecond=0)
    end_dt = _parse_iso_utc(window_end, "window_end").replace(second=0, microsecond=0)
    if end_dt < start_dt:
        raise ValueError("window_end cannot precede window_start")

    cur = start_dt
    expected: list[str] = []
    steps = 0
    while cur <= end_dt and len(expected) < cap and steps < 10080:
        cron_dow = (cur.weekday() + 1) % 7
        if cur.minute in minutes and cur.hour in hours and cur.day in doms and cur.month in months and cron_dow in dows:
            expected.append(_fmt_utc(cur))
        cur += timedelta(minutes=1)
        steps += 1

    return {
        "cron": cron,
        "window_start": _fmt_utc(start_dt),
        "window_end": _fmt_utc(end_dt),
        "expected_count": len(expected),
        "expected_runs": expected,
    }


def audit_job_heartbeats(
    job_name: str,
    cron: str,
    window_start: str,
    window_end: str,
    heartbeats: list[dict[str, Any]],
    grace_minutes: float = 5.0,
) -> dict[str, Any]:
    """Compare expected cron runs against actual heartbeats."""
    if not isinstance(heartbeats, list):
        raise ValueError("heartbeats must be a list")
    grace_sec = float(grace_minutes) * 60.0
    if grace_sec < 0:
        raise ValueError("grace_minutes cannot be negative")

    sched = compute_expected_runs(cron, window_start, window_end)
    expected_dts = [_parse_iso_utc(ts) for ts in sched["expected_runs"]]

    parsed_hb: list[dict[str, Any]] = []
    for idx, raw in enumerate(heartbeats):
        if not isinstance(raw, dict):
            raise ValueError(f"heartbeats[{idx}] must be an object")
        s_dt = _parse_iso_utc(raw.get("started_at", raw.get("timestamp", "")), f"heartbeats[{idx}].started_at")
        f_raw = raw.get("finished_at")
        f_dt = _parse_iso_utc(f_raw, f"heartbeats[{idx}].finished_at") if f_raw else s_dt
        if f_dt < s_dt:
            raise ValueError(f"heartbeats[{idx}] finished_at cannot precede started_at")
        status = str(raw.get("status", "ok")).strip().lower()
        parsed_hb.append(
            {
                "started_dt": s_dt,
                "finished_dt": f_dt,
                "duration_sec": (f_dt - s_dt).total_seconds(),
                "status": status,
                "matched": False,
            }
        )
    parsed_hb.sort(key=lambda r: r["started_dt"])

    missed: list[str] = []
    late: list[dict[str, Any]] = []
    failed: list[str] = []
    on_time = 0

    for exp_dt in expected_dts:
        candidate = None
        for hb in parsed_hb:
            if hb["matched"]:
                continue
            delta = (hb["started_dt"] - exp_dt).total_seconds()
            if -grace_sec <= delta <= grace_sec * 6.0:
                candidate = (hb, delta)
                break
        if candidate is None:
            missed.append(_fmt_utc(exp_dt))
            continue
        hb, delta = candidate
        hb["matched"] = True
        if hb["status"] not in {"ok", "success"}:
            failed.append(_fmt_utc(exp_dt))
        elif delta > grace_sec:
            late.append({"expected_at": _fmt_utc(exp_dt), "late_minutes": round(delta / 60.0, 2)})
        else:
            on_time += 1

    overlaps = 0
    for i in range(len(parsed_hb) - 1):
        if parsed_hb[i + 1]["started_dt"] < parsed_hb[i]["finished_dt"]:
            overlaps += 1

    total_exp = len(expected_dts)
    adherence = round(((total_exp - len(missed)) / total_exp * 100.0) if total_exp else 100.0, 2)
    avg_dur = round(sum(h["duration_sec"] for h in parsed_hb) / len(parsed_hb), 1) if parsed_hb else 0.0

    return {
        "job_name": job_name,
        "expected_count": total_exp,
        "on_time_count": on_time,
        "missed_count": len(missed),
        "late_count": len(late),
        "failed_count": len(failed),
        "overlap_count": overlaps,
        "adherence_pct": adherence,
        "avg_runtime_seconds": avg_dur,
        "missed_runs": missed,
        "late_runs": late,
        "failed_runs": failed,
    }


def build_escalation_alerts(
    jobs: list[dict[str, Any]],
    window_start: str,
    window_end: str,
) -> dict[str, Any]:
    """Build severity-classified escalation notices across monitored jobs."""
    if not isinstance(jobs, list):
        raise ValueError("jobs must be a list")

    alerts: list[dict[str, Any]] = []
    for job in jobs:
        audit = audit_job_heartbeats(
            job_name=str(job.get("name", "unnamed")),
            cron=str(job.get("cron", "0 * * * *")),
            window_start=window_start,
            window_end=window_end,
            heartbeats=job.get("heartbeats") or [],
            grace_minutes=float(job.get("grace_minutes", 5.0)),
        )
        owner = str(job.get("owner", "oncall")).strip()
        if audit["missed_count"] >= 2 or (audit["missed_count"] >= 1 and bool(job.get("critical", False))):
            alerts.append({"job": audit["job_name"], "severity": "SEV1", "owner": owner, "reason": f"{audit['missed_count']} missed run(s)"})
        elif audit["missed_count"] == 1 or audit["failed_count"] >= 1:
            alerts.append({"job": audit["job_name"], "severity": "SEV2", "owner": owner, "reason": f"missed={audit['missed_count']}, failed={audit['failed_count']}"})
        elif audit["late_count"] >= 1 or audit["overlap_count"] >= 1:
            alerts.append({"job": audit["job_name"], "severity": "SEV3", "owner": owner, "reason": f"late={audit['late_count']}, overlaps={audit['overlap_count']}"})

    return {"job_count": len(jobs), "alert_count": len(alerts), "alerts": alerts}


def summarize_job_reliability(
    jobs: list[dict[str, Any]],
    window_start: str,
    window_end: str,
) -> dict[str, Any]:
    """Summarize schedule adherence and runtime metrics per job."""
    if not isinstance(jobs, list):
        raise ValueError("jobs must be a list")
    rows = [
        audit_job_heartbeats(
            job_name=str(job.get("name", "unnamed")),
            cron=str(job.get("cron", "0 * * * *")),
            window_start=window_start,
            window_end=window_end,
            heartbeats=job.get("heartbeats") or [],
            grace_minutes=float(job.get("grace_minutes", 5.0)),
        )
        for job in jobs
    ]
    avg_adh = round(sum(r["adherence_pct"] for r in rows) / len(rows), 2) if rows else 100.0
    return {"job_count": len(rows), "average_adherence_pct": avg_adh, "jobs": rows}


TOOL_HANDLERS = {
    "compute_expected_runs": compute_expected_runs,
    "audit_job_heartbeats": audit_job_heartbeats,
    "build_escalation_alerts": build_escalation_alerts,
    "summarize_job_reliability": summarize_job_reliability,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scheduled Job Missed-Heartbeat Watchdog CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
