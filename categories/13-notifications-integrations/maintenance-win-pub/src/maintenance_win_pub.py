"""Scheduled Maintenance Window & Notice Kit (superai-maintenance-win-pub).

Pure Python 3.12 standard-library module for publishing multi-timezone
maintenance notices (banner, email, RFC 5545 ICS), detecting overlapping
windows, planning countdown reminders, and summarizing planned downtime.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-maintenance-win-pub"
DEFAULT_STATUS_URL = "https://status.example.test/maintenance"
DEFAULT_TIMEZONES: dict[str, float] = {"UTC": 0.0, "US-East": -4.0, "EU-Central": 2.0, "CST": 8.0}
IMPACT_LEVELS = ("none", "degraded", "read_only", "downtime")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "publish_maintenance_notice",
        "description": "Generate multi-timezone status banner, email copy, and RFC 5545 ICS invite for a maintenance window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "window_id": {"type": "string"},
                "title": {"type": "string"},
                "start_at": {"type": "string"},
                "end_at": {"type": "string"},
                "services": {"type": "array", "items": {"type": "string"}, "default": []},
                "impact": {"type": "string", "enum": list(IMPACT_LEVELS), "default": "degraded"},
                "description": {"type": "string", "default": ""},
                "timezones": {"type": "object", "default": {}},
                "status_page_url": {"type": "string", "default": DEFAULT_STATUS_URL},
            },
            "required": ["window_id", "title", "start_at", "end_at"],
        },
    },
    {
        "name": "detect_window_overlaps",
        "description": "Detect overlapping maintenance windows affecting shared services.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "windows": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["windows"],
        },
    },
    {
        "name": "build_countdown_schedule",
        "description": "Compute pre-maintenance reminder milestones leading up to and concluding a maintenance window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "window_id": {"type": "string"},
                "start_at": {"type": "string"},
                "end_at": {"type": "string"},
                "lead_hours": {"type": "array", "items": {"type": "number"}, "default": [72, 24, 1]},
            },
            "required": ["window_id", "start_at", "end_at"],
        },
    },
    {
        "name": "summarize_maintenance_calendar",
        "description": "Summarize planned maintenance count and total downtime minutes per service.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "windows": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["windows"],
        },
    },
]


def _parse_iso_utc(raw: str, field_name: str = "timestamp") -> datetime:
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 string")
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


def _fmt_ics(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def publish_maintenance_notice(
    window_id: str,
    title: str,
    start_at: str,
    end_at: str,
    services: list[str] | None = None,
    impact: str = "degraded",
    description: str = "",
    timezones: dict[str, float] | None = None,
    status_page_url: str = DEFAULT_STATUS_URL,
) -> dict[str, Any]:
    """Build multi-timezone banner, email copy, and RFC 5545 ICS invite."""
    wid = str(window_id).strip()
    clean_title = str(title).strip()
    if not wid or not clean_title:
        raise ValueError("window_id and title must be non-empty")
    imp = str(impact).strip().lower()
    if imp not in IMPACT_LEVELS:
        raise ValueError(f"Unsupported impact level: {impact!r}")
    base = str(status_page_url or DEFAULT_STATUS_URL).strip().rstrip("/")
    if not (base.lower().startswith("https://") or base.lower().startswith("http://")):
        raise ValueError(f"Unsupported status_page_url scheme: {status_page_url!r}")

    s_dt = _parse_iso_utc(start_at, "start_at")
    e_dt = _parse_iso_utc(end_at, "end_at")
    if e_dt <= s_dt:
        raise ValueError("end_at must be after start_at")

    duration_min = round((e_dt - s_dt).total_seconds() / 60.0, 1)
    svc_list = [str(s).strip() for s in (services or ["core-platform"]) if str(s).strip()]
    tz_map = {str(k): float(v) for k, v in (timezones or DEFAULT_TIMEZONES).items()}

    tz_lines: list[str] = []
    tz_table: dict[str, str] = {}
    for label, offset in tz_map.items():
        ls = s_dt + timedelta(hours=offset)
        le = e_dt + timedelta(hours=offset)
        span = f"{ls.strftime('%Y-%m-%d %H:%M')} - {le.strftime('%H:%M')} {label}"
        tz_table[label] = span
        tz_lines.append(f"- {span}")

    url = f"{base}/{wid.lower()}"
    detail = description.strip() or f"Planned maintenance on {', '.join(svc_list)}."
    banner = f"[MAINTENANCE] {clean_title} ({_fmt_utc(s_dt)} to {_fmt_utc(e_dt)}, {duration_min:.0f}m, impact: {imp.upper()})"
    email_text = "\n".join(
        [
            f"Subject: Scheduled Maintenance — {clean_title} ({wid})",
            "",
            detail,
            "",
            f"Affected Services: {', '.join(svc_list)}",
            f"Expected Impact: {imp.upper()} ({duration_min:.0f} minutes)",
            "",
            "Window Schedule:",
            *tz_lines,
            "",
            f"Live status updates: {url}",
        ]
    )

    uid_hash = hashlib.sha256(f"{wid}|{_fmt_utc(s_dt)}".encode("utf-8")).hexdigest()[:10]
    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SuperAI//maintenance-win-pub//EN",
        "BEGIN:VEVENT",
        f"UID:{uid_hash}@example.test",
        f"DTSTAMP:{_fmt_ics(s_dt)}",
        f"DTSTART:{_fmt_ics(s_dt)}",
        f"DTEND:{_fmt_ics(e_dt)}",
        f"SUMMARY:[Maintenance] {clean_title}",
        f"DESCRIPTION:{detail} | Impact: {imp.upper()} | Services: {', '.join(svc_list)}",
        f"URL:{url}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]

    return {
        "window_id": wid,
        "title": clean_title,
        "impact": imp,
        "duration_minutes": duration_min,
        "services": svc_list,
        "status_url": url,
        "timezone_schedule": tz_table,
        "banner": banner,
        "email_text": email_text,
        "ics": "\r\n".join(ics_lines) + "\r\n",
    }


def detect_window_overlaps(windows: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect overlapping maintenance windows affecting shared services."""
    if not isinstance(windows, list):
        raise ValueError("windows must be a list")

    parsed: list[tuple[datetime, datetime, str, set[str]]] = []
    for idx, raw in enumerate(windows):
        if not isinstance(raw, dict):
            raise ValueError(f"windows[{idx}] must be an object")
        wid = str(raw.get("window_id", f"MW-{idx + 1:02d}")).strip()
        s_dt = _parse_iso_utc(raw.get("start_at", ""), f"windows[{idx}].start_at")
        e_dt = _parse_iso_utc(raw.get("end_at", ""), f"windows[{idx}].end_at")
        if e_dt <= s_dt:
            raise ValueError(f"windows[{idx}] end_at must be after start_at")
        svcs = {str(s).strip() for s in (raw.get("services") or []) if str(s).strip()}
        parsed.append((s_dt, e_dt, wid, svcs))

    parsed.sort(key=lambda r: (r[0], r[1], r[2]))
    overlaps: list[dict[str, Any]] = []
    for i in range(len(parsed)):
        sa, ea, ida, svca = parsed[i]
        for j in range(i + 1, len(parsed)):
            sb, eb, idb, svcb = parsed[j]
            if sb >= ea:
                break
            shared = sorted(svca & svcb)
            if shared or (not svca and not svcb):
                ov_end = min(ea, eb)
                overlaps.append(
                    {
                        "window_a": ida,
                        "window_b": idb,
                        "shared_services": shared,
                        "overlap_start": _fmt_utc(sb),
                        "overlap_end": _fmt_utc(ov_end),
                        "overlap_minutes": round((ov_end - sb).total_seconds() / 60.0, 1),
                    }
                )

    return {
        "window_count": len(parsed),
        "overlap_count": len(overlaps),
        "has_conflicts": len(overlaps) > 0,
        "overlaps": overlaps,
    }


def build_countdown_schedule(
    window_id: str,
    start_at: str,
    end_at: str,
    lead_hours: list[float] | None = None,
) -> dict[str, Any]:
    """Generate pre-maintenance reminder milestones."""
    wid = str(window_id).strip()
    s_dt = _parse_iso_utc(start_at, "start_at")
    e_dt = _parse_iso_utc(end_at, "end_at")
    if e_dt <= s_dt:
        raise ValueError("end_at must be after start_at")

    leads = sorted({float(h) for h in (lead_hours if lead_hours is not None else [72, 24, 1]) if float(h) > 0}, reverse=True)
    milestones: list[dict[str, Any]] = []
    for hr in leads:
        milestones.append(
            {
                "kind": f"reminder_minus_{hr:g}h",
                "timestamp": _fmt_utc(s_dt - timedelta(hours=hr)),
                "label": f"{hr:g}h before maintenance start",
            }
        )
    milestones.append({"kind": "maintenance_start", "timestamp": _fmt_utc(s_dt), "label": "Maintenance window begins"})
    milestones.append({"kind": "maintenance_end", "timestamp": _fmt_utc(e_dt), "label": "Maintenance window concludes"})
    return {
        "window_id": wid,
        "milestone_count": len(milestones),
        "milestones": milestones,
    }


def summarize_maintenance_calendar(windows: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize total planned downtime minutes per service."""
    if not isinstance(windows, list):
        raise ValueError("windows must be a list")

    service_stats: dict[str, dict[str, Any]] = {}
    total_window_min = 0.0
    high_impact = 0

    for idx, raw in enumerate(windows):
        s_dt = _parse_iso_utc(raw.get("start_at", ""), f"windows[{idx}].start_at")
        e_dt = _parse_iso_utc(raw.get("end_at", ""), f"windows[{idx}].end_at")
        if e_dt <= s_dt:
            raise ValueError(f"windows[{idx}] end_at must be after start_at")
        dur = (e_dt - s_dt).total_seconds() / 60.0
        total_window_min += dur
        imp = str(raw.get("impact", "degraded")).strip().lower()
        if imp in {"read_only", "downtime"}:
            high_impact += 1
        for svc in raw.get("services") or ["unspecified"]:
            name = str(svc).strip() or "unspecified"
            row = service_stats.setdefault(name, {"window_count": 0, "total_minutes": 0.0})
            row["window_count"] += 1
            row["total_minutes"] = round(row["total_minutes"] + dur, 1)

    return {
        "window_count": len(windows),
        "high_impact_count": high_impact,
        "total_window_minutes": round(total_window_min, 1),
        "services": service_stats,
    }


TOOL_HANDLERS = {
    "publish_maintenance_notice": publish_maintenance_notice,
    "detect_window_overlaps": detect_window_overlaps,
    "build_countdown_schedule": build_countdown_schedule,
    "summarize_maintenance_calendar": summarize_maintenance_calendar,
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
    parser = argparse.ArgumentParser(description="Scheduled Maintenance Window & Notice Kit CLI")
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
