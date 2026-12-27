"""Cross-Timezone Digest Schedule Alignment Lab (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-cron-digest-align"

DOW_NAMES = {0: "Sun", 1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri", 6: "Sat"}


def _parse_cron_utc(expr: str) -> dict[str, Any]:
    parts = str(expr or "").strip().split()
    if len(parts) != 5:
        raise ValueError(f"Expected 5-field cron expression 'M H * * DOW', got: {expr}")
    minute_tok, hour_tok, _, _, dow_tok = parts
    if not minute_tok.isdigit() or not (0 <= int(minute_tok) <= 59):
        raise ValueError(f"Minute field must be an integer 0..59, got: {minute_tok}")
    if not hour_tok.isdigit() or not (0 <= int(hour_tok) <= 23):
        raise ValueError(f"Hour field must be an integer 0..23, got: {hour_tok}")
    minute = int(minute_tok)
    hour = int(hour_tok)
    dows = _parse_dow(dow_tok)
    return {"minute": minute, "hour": hour, "dows": dows, "raw": expr.strip()}


def _parse_dow(token: str) -> list[int]:
    if token == "*":
        return [0, 1, 2, 3, 4, 5, 6]
    values: set[int] = set()
    for part in token.split(","):
        part = part.strip()
        if "-" in part:
            lo_s, hi_s = part.split("-", 1)
            lo, hi = int(lo_s), int(hi_s)
            if lo < 0 or hi > 7 or lo > hi:
                raise ValueError(f"Invalid DOW range: {part}")
            for d in range(lo, hi + 1):
                values.add(0 if d == 7 else d)
        else:
            d = int(part)
            if d < 0 or d > 7:
                raise ValueError(f"Invalid DOW value: {part}")
            values.add(0 if d == 7 else d)
    return sorted(values)


def _normalize_regions(regions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(regions, list) or not regions:
        raise ValueError("regions must be a non-empty list.")
    result: list[dict[str, Any]] = []
    for idx, entry in enumerate(regions):
        name = str(entry.get("name", f"region-{idx + 1}")).strip()
        offset = float(entry.get("utc_offset_hours", 0.0))
        if not (-14.0 <= offset <= 14.0):
            raise ValueError(f"Region '{name}' utc_offset_hours out of range.")
        weight = float(entry.get("weight", 1.0))
        if weight <= 0:
            raise ValueError(f"Region '{name}' weight must be positive.")
        result.append({"name": name, "utc_offset_hours": offset, "weight": weight})
    return result


def _local_arrival(utc_hour: int, utc_minute: int, offset_hours: float) -> tuple[int, int, int]:
    total_min = utc_hour * 60 + utc_minute + int(round(offset_hours * 60))
    day_shift = total_min // 1440
    local_mod = total_min % 1440
    return local_mod // 60, local_mod % 60, day_shift


def _classify_local_hour(hour: int, morning_start: int, morning_end: int, quiet_start: int, quiet_end: int) -> str:
    if morning_start <= hour < morning_end:
        return "morning_ideal"
    in_quiet = (
        (hour >= quiet_start or hour < quiet_end)
        if quiet_start > quiet_end
        else (quiet_start <= hour < quiet_end)
    )
    if in_quiet:
        return "quiet_hours"
    return "workday_ok"


def audit_digest_cron(
    cron_utc: str,
    regions: list[dict[str, Any]],
    morning_start_hour: int = 8,
    morning_end_hour: int = 11,
    quiet_start_hour: int = 21,
    quiet_end_hour: int = 7,
) -> dict[str, Any]:
    """Audit a UTC digest cron schedule across regional timezones."""
    parsed = _parse_cron_utc(cron_utc)
    regs = _normalize_regions(regions)

    region_reports: list[dict[str, Any]] = []
    quiet_regions: list[str] = []
    weekend_regions: list[str] = []
    weighted_score = 0.0
    total_weight = sum(r["weight"] for r in regs)

    for reg in regs:
        lh, lm, day_shift = _local_arrival(parsed["hour"], parsed["minute"], reg["utc_offset_hours"])
        slot_type = _classify_local_hour(lh, morning_start_hour, morning_end_hour, quiet_start_hour, quiet_end_hour)
        local_dows = sorted({(d + day_shift) % 7 for d in parsed["dows"]})
        hits_weekend = any(d in (0, 6) for d in local_dows) and not set(parsed["dows"]) == {0, 1, 2, 3, 4, 5, 6}

        if slot_type == "quiet_hours":
            quiet_regions.append(reg["name"])
            base_score = 20.0
        elif slot_type == "morning_ideal":
            base_score = 100.0
        else:
            base_score = 70.0
        if hits_weekend:
            weekend_regions.append(reg["name"])
            base_score = max(0.0, base_score - 25.0)
        weighted_score += base_score * reg["weight"]

        region_reports.append(
            {
                "region": reg["name"],
                "utc_offset_hours": reg["utc_offset_hours"],
                "local_time": f"{lh:02d}:{lm:02d}",
                "day_shift": day_shift,
                "local_dows": [DOW_NAMES[d] for d in local_dows],
                "slot_quality": slot_type,
                "hits_weekend_shift": hits_weekend,
            }
        )

    score = round(weighted_score / total_weight, 2) if total_weight else 0.0
    return {
        "cron_utc": parsed["raw"],
        "alignment_score": score,
        "quiet_hour_regions": quiet_regions,
        "weekend_shift_regions": weekend_regions,
        "regions": region_reports,
    }


def recommend_utc_slot(
    regions: list[dict[str, Any]],
    minute: int = 0,
    dow_expr: str = "1-5",
    morning_start_hour: int = 8,
    morning_end_hour: int = 11,
) -> dict[str, Any]:
    """Find the UTC send hour maximizing weighted morning-inbox alignment."""
    if not (0 <= minute <= 59):
        raise ValueError("minute must be in 0..59.")
    regs = _normalize_regions(regions)
    candidates: list[dict[str, Any]] = []
    for hour in range(24):
        expr = f"{minute} {hour} * * {dow_expr}"
        audit = audit_digest_cron(
            expr,
            regs,
            morning_start_hour=morning_start_hour,
            morning_end_hour=morning_end_hour,
        )
        candidates.append(
            {
                "cron_utc": expr,
                "utc_hour": hour,
                "alignment_score": audit["alignment_score"],
                "quiet_count": len(audit["quiet_hour_regions"]),
                "weekend_count": len(audit["weekend_shift_regions"]),
            }
        )
    candidates.sort(key=lambda c: (-c["alignment_score"], c["quiet_count"], c["weekend_count"], c["utc_hour"]))
    return {
        "best_slot": candidates[0],
        "top_slots": candidates[:5],
    }


def detect_send_collisions(
    jobs: list[dict[str, str]],
    window_minutes: int = 10,
) -> dict[str, Any]:
    """Detect digest cron jobs firing within the same UTC burst window."""
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("jobs must be a non-empty list.")
    if window_minutes < 0:
        raise ValueError("window_minutes must be non-negative.")

    parsed_jobs: list[dict[str, Any]] = []
    for idx, job in enumerate(jobs):
        jid = str(job.get("id", f"job-{idx + 1}")).strip()
        p = _parse_cron_utc(str(job["cron_utc"]))
        parsed_jobs.append({"id": jid, "minute_of_day": p["hour"] * 60 + p["minute"], "dows": set(p["dows"])})

    parsed_jobs.sort(key=lambda j: (j["minute_of_day"], j["id"]))
    collisions: list[dict[str, Any]] = []
    for i in range(len(parsed_jobs)):
        for j in range(i + 1, len(parsed_jobs)):
            a, b = parsed_jobs[i], parsed_jobs[j]
            shared_dows = sorted(a["dows"] & b["dows"])
            if not shared_dows:
                continue
            gap = abs(b["minute_of_day"] - a["minute_of_day"])
            wrap_gap = min(gap, 1440 - gap)
            if wrap_gap <= window_minutes:
                collisions.append(
                    {
                        "job_a": a["id"],
                        "job_b": b["id"],
                        "gap_minutes": wrap_gap,
                        "shared_dows": [DOW_NAMES[d] for d in shared_dows],
                    }
                )

    return {
        "job_count": len(parsed_jobs),
        "has_collisions": len(collisions) > 0,
        "collision_count": len(collisions),
        "collisions": collisions,
    }


def render_alignment_matrix_md(
    cron_utc: str,
    regions: list[dict[str, Any]],
    title: str = "Digest Schedule Alignment Matrix",
) -> dict[str, Any]:
    """Render a Markdown table showing regional arrival times and slot quality."""
    audit = audit_digest_cron(cron_utc, regions)
    lines = [
        f"# {title}",
        "",
        f"- **UTC Cron**: `{audit['cron_utc']}`",
        f"- **Alignment Score**: {audit['alignment_score']}/100",
        "",
        "| Region | Offset | Local Time | Local Days | Quality | Weekend Shift |",
        "| --- | ---: | --- | --- | --- | --- |",
    ]
    for r in audit["regions"]:
        off = f"UTC{r['utc_offset_hours']:+g}"
        days = ", ".join(r["local_dows"])
        wk = "yes" if r["hits_weekend_shift"] else "no"
        lines.append(
            f"| {r['region']} | {off} | `{r['local_time']}` | {days} | `{r['slot_quality']}` | {wk} |"
        )
    return {
        "title": title,
        "alignment_score": audit["alignment_score"],
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_digest_cron",
        "description": "Audit a UTC digest cron expression across regional timezones for quiet hours and weekends.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cron_utc": {"type": "string"},
                "regions": {"type": "array", "items": {"type": "object"}},
                "morning_start_hour": {"type": "integer", "default": 8},
                "morning_end_hour": {"type": "integer", "default": 11},
                "quiet_start_hour": {"type": "integer", "default": 21},
                "quiet_end_hour": {"type": "integer", "default": 7},
            },
            "required": ["cron_utc", "regions"],
        },
    },
    {
        "name": "recommend_utc_slot",
        "description": "Find the UTC send hour maximizing weighted morning-inbox alignment across regions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "regions": {"type": "array", "items": {"type": "object"}},
                "minute": {"type": "integer", "default": 0},
                "dow_expr": {"type": "string", "default": "1-5"},
                "morning_start_hour": {"type": "integer", "default": 8},
                "morning_end_hour": {"type": "integer", "default": 11},
            },
            "required": ["regions"],
        },
    },
    {
        "name": "detect_send_collisions",
        "description": "Detect digest cron jobs firing within the same UTC burst window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs": {"type": "array", "items": {"type": "object"}},
                "window_minutes": {"type": "integer", "default": 10},
            },
            "required": ["jobs"],
        },
    },
    {
        "name": "render_alignment_matrix_md",
        "description": "Render a Markdown table showing regional arrival times and slot quality.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cron_utc": {"type": "string"},
                "regions": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Digest Schedule Alignment Matrix"},
            },
            "required": ["cron_utc", "regions"],
        },
    },
]

TOOL_HANDLERS = {
    "audit_digest_cron": audit_digest_cron,
    "recommend_utc_slot": recommend_utc_slot,
    "detect_send_collisions": detect_send_collisions,
    "render_alignment_matrix_md": render_alignment_matrix_md,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-Timezone Digest Schedule Alignment CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
