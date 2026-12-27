"""Pure-stdlib global notification digest cron scheduler and queue smoother."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-digest-cron-plan"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_digest_schedule",
        "description": "Map per-timezone user cohorts into UTC hourly digest delivery buckets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cohorts": {"type": "array", "items": {"type": "object"}},
                "default_local_hour": {"type": "integer", "minimum": 0, "maximum": 23},
            },
            "required": ["cohorts"],
        },
    },
    {
        "name": "smooth_delivery_spikes",
        "description": "Smooth overloaded UTC hourly digest buckets across adjacent jitter hours.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cohorts": {"type": "array", "items": {"type": "object"}},
                "max_users_per_hour": {"type": "integer", "minimum": 1},
                "jitter_hours": {"type": "integer", "minimum": 0, "maximum": 6},
                "default_local_hour": {"type": "integer", "minimum": 0, "maximum": 23},
            },
            "required": ["cohorts"],
        },
    },
    {
        "name": "estimate_throughput_bounds",
        "description": "Estimate messages/sec, batch counts, and worker concurrency from hourly loads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hourly_buckets": {"type": "array", "items": {"type": "integer"}},
                "sla_minutes": {"type": "integer", "minimum": 1},
                "msgs_per_worker_per_sec": {"type": "number"},
                "batch_size": {"type": "integer", "minimum": 1},
            },
            "required": ["hourly_buckets"],
        },
    },
    {
        "name": "audit_timezone_alignment",
        "description": "Audit local-hour drift between target delivery hours and smoothed UTC assignments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assignments": {"type": "array", "items": {"type": "object"}},
                "max_drift_hours": {"type": "integer", "minimum": 0},
            },
            "required": ["assignments"],
        },
    },
    {
        "name": "render_schedule_markdown",
        "description": "Export a Markdown table summarizing hourly digest volume and smoothing metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cohorts": {"type": "array", "items": {"type": "object"}},
                "max_users_per_hour": {"type": "integer"},
                "jitter_hours": {"type": "integer"},
                "title": {"type": "string"},
            },
            "required": ["cohorts"],
        },
    },
]


def _normalize_cohorts(cohorts: list[dict[str, Any]], default_local_hour: int) -> list[dict[str, Any]]:
    if not isinstance(cohorts, list) or not cohorts:
        raise ValueError("cohorts must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, ch in enumerate(cohorts):
        if not isinstance(ch, dict):
            raise ValueError(f"cohorts[{idx}] must be an object")
        tz = int(ch.get("tz_offset", 0))
        if not (-12 <= tz <= 14):
            raise ValueError(f"cohorts[{idx}] tz_offset must be within -12..14")
        users = int(ch.get("users", 0))
        if users < 0:
            raise ValueError(f"cohorts[{idx}] users cannot be negative")
        local_hr = int(ch.get("local_hour", default_local_hour)) % 24
        freq = str(ch.get("frequency", "daily")).strip().lower()
        out.append({
            "id": str(ch.get("id", f"tz{tz:+d}-{idx + 1}")).strip(),
            "tz_offset": tz,
            "users": users,
            "local_hour": local_hr,
            "frequency": freq,
            "target_utc_hour": (local_hr - tz) % 24,
        })
    return out


def _circular_diff(a: int, b: int) -> int:
    diff = abs((a % 24) - (b % 24))
    return min(diff, 24 - diff)


def build_digest_schedule(
    cohorts: list[dict[str, Any]],
    default_local_hour: int = 9,
) -> dict[str, Any]:
    """Map timezone cohorts to 24 UTC hourly buckets and compute peak/average metrics."""
    norm = _normalize_cohorts(cohorts, default_local_hour)
    buckets = [0] * 24
    assignments: list[dict[str, Any]] = []

    for ch in norm:
        hr = ch["target_utc_hour"]
        buckets[hr] += ch["users"]
        assignments.append({
            "cohort_id": ch["id"],
            "tz_offset": ch["tz_offset"],
            "users": ch["users"],
            "target_utc_hour": hr,
            "scheduled_utc_hour": hr,
            "drift_hours": 0,
            "cron_expr": f"0 {hr} * * *" if ch["frequency"] == "daily" else f"0 {hr} * * 1",
        })

    total = sum(buckets)
    peak = max(buckets)
    avg = round(total / 24.0, 2)
    peak_to_avg = round(peak / avg, 2) if avg > 0 else 0.0
    peak_hour = buckets.index(peak)
    return {
        "total_users": total,
        "peak_users": peak,
        "peak_hour_utc": peak_hour,
        "avg_users_per_hour": avg,
        "peak_to_avg_ratio": peak_to_avg,
        "hourly_buckets": buckets,
        "assignments": assignments,
    }


def smooth_delivery_spikes(
    cohorts: list[dict[str, Any]],
    max_users_per_hour: int | None = None,
    jitter_hours: int = 2,
    default_local_hour: int = 9,
) -> dict[str, Any]:
    """Redistribute overloaded UTC hours across +/- jitter_hours to smooth queue spikes."""
    if not (0 <= int(jitter_hours) <= 6):
        raise ValueError("jitter_hours must be between 0 and 6")
    norm = _normalize_cohorts(cohorts, default_local_hour)
    total = sum(c["users"] for c in norm)
    cap = int(max_users_per_hour) if max_users_per_hour is not None else max(1, math.ceil((total / 24.0) * 1.5))
    if cap <= 0:
        raise ValueError("max_users_per_hour must be positive")

    raw_sched = build_digest_schedule(cohorts, default_local_hour=default_local_hour)
    buckets = [0] * 24
    assignments: list[dict[str, Any]] = []
    jit = int(jitter_hours)

    ordered = sorted(norm, key=lambda c: (-c["users"], c["target_utc_hour"], c["id"]))
    for ch in ordered:
        remaining = ch["users"]
        target = ch["target_utc_hour"]
        candidate_offsets = [0]
        for d in range(1, jit + 1):
            candidate_offsets.extend([d, -d])
        candidate_hours = [(target + d) % 24 for d in candidate_offsets]

        for hr in candidate_hours:
            if remaining <= 0:
                break
            room = cap - buckets[hr]
            if room <= 0:
                continue
            placed = min(remaining, room)
            buckets[hr] += placed
            remaining -= placed
            assignments.append({
                "cohort_id": ch["id"],
                "tz_offset": ch["tz_offset"],
                "users": placed,
                "target_utc_hour": target,
                "scheduled_utc_hour": hr,
                "drift_hours": _circular_diff(target, hr),
                "cron_expr": f"0 {hr} * * *" if ch["frequency"] == "daily" else f"0 {hr} * * 1",
            })

        if remaining > 0:
            least_hr = min(candidate_hours, key=lambda h: (buckets[h], _circular_diff(target, h), h))
            buckets[least_hr] += remaining
            assignments.append({
                "cohort_id": ch["id"],
                "tz_offset": ch["tz_offset"],
                "users": remaining,
                "target_utc_hour": target,
                "scheduled_utc_hour": least_hr,
                "drift_hours": _circular_diff(target, least_hr),
                "cron_expr": f"0 {least_hr} * * *" if ch["frequency"] == "daily" else f"0 {least_hr} * * 1",
            })

    peak = max(buckets)
    avg = round(total / 24.0, 2)
    ratio = round(peak / avg, 2) if avg > 0 else 0.0
    reduction = round(((raw_sched["peak_users"] - peak) / raw_sched["peak_users"]) * 100.0, 2) if raw_sched["peak_users"] > 0 else 0.0
    return {
        "cap_per_hour": cap,
        "jitter_hours": jit,
        "raw_peak_users": raw_sched["peak_users"],
        "smoothed_peak_users": peak,
        "peak_reduction_pct": reduction,
        "peak_to_avg_ratio": ratio,
        "hourly_buckets": buckets,
        "assignments": assignments,
    }


def estimate_throughput_bounds(
    hourly_buckets: list[int],
    sla_minutes: int = 15,
    msgs_per_worker_per_sec: float = 25.0,
    batch_size: int = 500,
) -> dict[str, Any]:
    """Compute required messages/sec, batch counts, and worker pool sizing."""
    if not isinstance(hourly_buckets, list) or not hourly_buckets:
        raise ValueError("hourly_buckets must be a non-empty list")
    if sla_minutes <= 0 or msgs_per_worker_per_sec <= 0 or batch_size <= 0:
        raise ValueError("sla_minutes, msgs_per_worker_per_sec, and batch_size must be positive")
    clean = [int(v) for v in hourly_buckets]
    if any(v < 0 for v in clean):
        raise ValueError("hourly_buckets cannot contain negative counts")

    peak = max(clean)
    avg = sum(clean) / len(clean)
    window_sec = float(sla_minutes) * 60.0
    peak_mps = round(peak / window_sec, 2)
    avg_mps = round(avg / window_sec, 2)
    workers_needed = max(1, math.ceil(peak_mps / float(msgs_per_worker_per_sec))) if peak > 0 else 0
    peak_batches = math.ceil(peak / int(batch_size)) if peak > 0 else 0

    return {
        "peak_hour_users": peak,
        "avg_hour_users": round(avg, 2),
        "sla_minutes": int(sla_minutes),
        "peak_msgs_per_sec": peak_mps,
        "avg_msgs_per_sec": avg_mps,
        "workers_needed": workers_needed,
        "peak_batches": peak_batches,
        "batch_size": int(batch_size),
    }


def audit_timezone_alignment(
    assignments: list[dict[str, Any]],
    max_drift_hours: int = 2,
) -> dict[str, Any]:
    """Audit delivery drift between target and scheduled UTC hours."""
    if not isinstance(assignments, list):
        raise ValueError("assignments must be a list")
    if max_drift_hours < 0:
        raise ValueError("max_drift_hours cannot be negative")

    total_users = 0
    exact_users = 0
    weighted_drift = 0.0
    max_seen = 0
    breaches: list[dict[str, Any]] = []

    for row in assignments:
        users = int(row.get("users", 0))
        target = int(row.get("target_utc_hour", 0))
        sched = int(row.get("scheduled_utc_hour", target))
        drift = _circular_diff(target, sched)
        total_users += users
        weighted_drift += users * drift
        max_seen = max(max_seen, drift)
        if drift == 0:
            exact_users += users
        if drift > max_drift_hours:
            breaches.append({
                "cohort_id": str(row.get("cohort_id", "unknown")),
                "users": users,
                "drift_hours": drift,
            })

    avg_drift = round(weighted_drift / total_users, 2) if total_users > 0 else 0.0
    exact_pct = round((exact_users / total_users) * 100.0, 2) if total_users > 0 else 0.0
    return {
        "total_users": total_users,
        "exact_match_pct": exact_pct,
        "weighted_avg_drift_hours": avg_drift,
        "max_drift_seen": max_seen,
        "breach_count": len(breaches),
        "compliant": len(breaches) == 0,
        "breaches": breaches,
    }


def render_schedule_markdown(
    cohorts: list[dict[str, Any]],
    max_users_per_hour: int | None = None,
    jitter_hours: int = 2,
    title: str = "Digest Cron Schedule",
) -> dict[str, Any]:
    """Render a Markdown report comparing raw vs smoothed hourly delivery loads."""
    raw = build_digest_schedule(cohorts)
    sm = smooth_delivery_spikes(cohorts, max_users_per_hour=max_users_per_hour, jitter_hours=jitter_hours)
    tp = estimate_throughput_bounds(sm["hourly_buckets"])

    lines = [
        f"# {title}",
        "",
        f"- Users: {raw['total_users']} | Raw Peak: {raw['peak_users']} | Smoothed Peak: {sm['smoothed_peak_users']} ({sm['peak_reduction_pct']}% reduction)",
        f"- Peak Rate (15m SLA): {tp['peak_msgs_per_sec']} msg/s | Workers Needed: {tp['workers_needed']}",
        "",
        "| UTC Hour | Raw Users | Smoothed Users |",
        "| ---: | ---: | ---: |",
    ]
    for hr in range(24):
        if raw["hourly_buckets"][hr] > 0 or sm["hourly_buckets"][hr] > 0:
            lines.append(f"| {hr:02d}:00 | {raw['hourly_buckets'][hr]} | {sm['hourly_buckets'][hr]} |")
    return {"format": "markdown", "content": "\n".join(lines), "total_users": raw["total_users"]}


_HANDLERS = {
    "build_digest_schedule": build_digest_schedule,
    "smooth_delivery_spikes": smooth_delivery_spikes,
    "estimate_throughput_bounds": estimate_throughput_bounds,
    "audit_timezone_alignment": audit_timezone_alignment,
    "render_schedule_markdown": render_schedule_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Global notification digest cron scheduler")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
