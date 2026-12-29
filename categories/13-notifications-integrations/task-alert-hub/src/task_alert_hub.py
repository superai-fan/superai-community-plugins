#!/usr/bin/env python3
"""Task Alert Hub - pure-stdlib alert router, suppressor, escalator, and formatter."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-task-alert-hub"

SEVERITY_ORDER = ("info", "warning", "high", "critical")
SEVERITY_RANK = {name: idx for idx, name in enumerate(SEVERITY_ORDER)}

DEFAULT_CHANNEL_MAP: dict[str, list[str]] = {
    "info": ["inbox"],
    "warning": ["inbox", "chat_digest"],
    "high": ["inbox", "chat_realtime"],
    "critical": ["inbox", "chat_realtime", "oncall_page"],
}

DEFAULT_ESCALATION_RULES: list[dict[str, Any]] = [
    {"min_retries": 2, "min_duration_seconds": 0, "promote_to": "high", "extra_channels": ["chat_realtime"]},
    {"min_retries": 4, "min_duration_seconds": 0, "promote_to": "critical", "extra_channels": ["oncall_page"]},
    {"min_retries": 0, "min_duration_seconds": 1800, "promote_to": "critical", "extra_channels": ["oncall_page"]},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "route_alert",
        "description": "Route a task-completion alert through dedup/throttle, quiet-hours suppression, and escalation rules.",
        "inputSchema": {
            "type": "object",
            "required": ["alert"],
            "properties": {
                "alert": {"type": "object"},
                "recent_history": {"type": "array", "items": {"type": "object"}},
                "quiet_hours": {"type": "object"},
                "throttle_seconds": {"type": "integer", "minimum": 0},
                "escalation_rules": {"type": "array", "items": {"type": "object"}},
                "channel_map": {"type": "object"},
            },
        },
    },
    {
        "name": "evaluate_escalation",
        "description": "Compute escalated severity and target channels from retry count and duration.",
        "inputSchema": {
            "type": "object",
            "required": ["severity"],
            "properties": {
                "severity": {"type": "string", "enum": list(SEVERITY_ORDER)},
                "retry_count": {"type": "integer", "minimum": 0},
                "duration_seconds": {"type": "integer", "minimum": 0},
                "rules": {"type": "array", "items": {"type": "object"}},
                "channel_map": {"type": "object"},
            },
        },
    },
    {
        "name": "format_payload",
        "description": "Format an alert event into a structured json, markdown, or plain-text notification payload.",
        "inputSchema": {
            "type": "object",
            "required": ["alert"],
            "properties": {
                "alert": {"type": "object"},
                "format": {"type": "string", "enum": ["json", "markdown", "plain"]},
                "channels": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
]


def _parse_iso_datetime(value: str) -> dt.datetime:
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = dt.datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def _parse_hhmm(value: str) -> int:
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid time format (expected HH:MM): {value!r}")
    hour = int(parts[0])
    minute = int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Time out of range: {value!r}")
    return hour * 60 + minute


def _compute_fingerprint(alert: dict[str, Any]) -> str:
    source = str(alert.get("source", "default"))
    task_id = str(alert.get("task_id", ""))
    status = str(alert.get("status", ""))
    title = str(alert.get("title", "")).strip().lower()
    raw = f"{source}|{task_id}|{status}|{title}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _normalize_severity(raw: Any) -> str:
    sev = str(raw or "info").strip().lower()
    if sev not in SEVERITY_RANK:
        raise ValueError(f"Unsupported severity: {raw!r} (expected one of {SEVERITY_ORDER})")
    return sev


def _is_in_quiet_hours(timestamp: dt.datetime, quiet_hours: dict[str, Any] | None) -> bool:
    if not quiet_hours or not quiet_hours.get("enabled", True):
        return False
    start_str = quiet_hours.get("start")
    end_str = quiet_hours.get("end")
    if not start_str or not end_str:
        return False
    offset_minutes = int(quiet_hours.get("utc_offset_minutes", 0))
    local_tz = dt.timezone(dt.timedelta(minutes=offset_minutes))
    local_dt = timestamp.astimezone(local_tz)
    current = local_dt.hour * 60 + local_dt.minute
    start_m = _parse_hhmm(str(start_str))
    end_m = _parse_hhmm(str(end_str))
    if start_m == end_m:
        return False
    if start_m < end_m:
        return start_m <= current < end_m
    return current >= start_m or current < end_m


def evaluate_escalation(arguments: dict[str, Any]) -> dict[str, Any]:
    """Evaluate escalation rules for a given severity and failure metadata."""
    base_severity = _normalize_severity(arguments.get("severity"))
    retry_count = int(arguments.get("retry_count", 0))
    duration_seconds = int(arguments.get("duration_seconds", 0))
    if retry_count < 0 or duration_seconds < 0:
        raise ValueError("retry_count and duration_seconds must be non-negative")

    rules = arguments.get("rules")
    if rules is None:
        rules = DEFAULT_ESCALATION_RULES
    if not isinstance(rules, list):
        raise ValueError("rules must be a list")

    channel_map = arguments.get("channel_map") or DEFAULT_CHANNEL_MAP
    effective = base_severity
    extra_channels: list[str] = []
    matched_rules: list[int] = []

    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            continue
        min_retries = int(rule.get("min_retries", 0))
        min_duration = int(rule.get("min_duration_seconds", 0))
        if retry_count >= min_retries and duration_seconds >= min_duration:
            target = _normalize_severity(rule.get("promote_to", effective))
            if SEVERITY_RANK[target] > SEVERITY_RANK[effective]:
                effective = target
            for ch in rule.get("extra_channels", []):
                ch_name = str(ch).strip()
                if ch_name and ch_name not in extra_channels:
                    extra_channels.append(ch_name)
            matched_rules.append(idx)

    channels: list[str] = []
    for ch in list(channel_map.get(effective, DEFAULT_CHANNEL_MAP[effective])) + extra_channels:
        ch_name = str(ch).strip()
        if ch_name and ch_name not in channels:
            channels.append(ch_name)

    return {
        "base_severity": base_severity,
        "effective_severity": effective,
        "escalated": SEVERITY_RANK[effective] > SEVERITY_RANK[base_severity],
        "channels": channels,
        "matched_rule_indices": matched_rules,
    }


def route_alert(arguments: dict[str, Any]) -> dict[str, Any]:
    """Route a task alert with dedup/throttle, quiet-hours, and escalation logic."""
    alert = arguments.get("alert")
    if not isinstance(alert, dict):
        raise ValueError("alert must be an object")
    if not alert.get("title"):
        raise ValueError("alert.title is required")

    ts_raw = alert.get("timestamp")
    event_ts = _parse_iso_datetime(str(ts_raw)) if ts_raw else dt.datetime(2026, 1, 1, 12, 0, tzinfo=dt.timezone.utc)
    fingerprint = str(alert.get("fingerprint") or _compute_fingerprint(alert))
    throttle_seconds = int(arguments.get("throttle_seconds", 300))
    if throttle_seconds < 0:
        raise ValueError("throttle_seconds must be non-negative")

    escalation = evaluate_escalation({
        "severity": alert.get("severity", "info"),
        "retry_count": int(alert.get("retry_count", 0)),
        "duration_seconds": int(alert.get("duration_seconds", 0)),
        "rules": arguments.get("escalation_rules"),
        "channel_map": arguments.get("channel_map"),
    })
    effective_severity = escalation["effective_severity"]

    recent_history = arguments.get("recent_history") or []
    if not isinstance(recent_history, list):
        raise ValueError("recent_history must be a list")

    deduplicated = False
    suppressed_by = ""
    reasons: list[str] = []

    for prev in recent_history:
        if not isinstance(prev, dict):
            continue
        prev_fp = str(prev.get("fingerprint") or _compute_fingerprint(prev))
        prev_ts_raw = prev.get("timestamp")
        if prev_fp != fingerprint or not prev_ts_raw:
            continue
        prev_ts = _parse_iso_datetime(str(prev_ts_raw))
        elapsed = (event_ts - prev_ts).total_seconds()
        if 0 <= elapsed < throttle_seconds:
            deduplicated = True
            suppressed_by = "throttle_window"
            reasons.append(f"duplicate within {throttle_seconds}s window ({int(elapsed)}s elapsed)")
            break

    quiet_hours = arguments.get("quiet_hours")
    in_quiet = _is_in_quiet_hours(event_ts, quiet_hours if isinstance(quiet_hours, dict) else None)
    bypass_threshold = _normalize_severity(
        quiet_hours.get("bypass_severity", "critical") if isinstance(quiet_hours, dict) else "critical"
    )
    quiet_suppressed = False
    if not deduplicated and in_quiet:
        if SEVERITY_RANK[effective_severity] < SEVERITY_RANK[bypass_threshold]:
            quiet_suppressed = True
            suppressed_by = "quiet_hours"
            reasons.append(f"severity '{effective_severity}' suppressed during quiet hours (bypass >= '{bypass_threshold}')")
        else:
            reasons.append(f"severity '{effective_severity}' bypassed quiet hours")

    deliver = not deduplicated and not quiet_suppressed
    action = "deliver" if deliver else "suppress"
    if escalation["escalated"]:
        reasons.append(f"escalated from '{escalation['base_severity']}' to '{effective_severity}'")

    return {
        "action": action,
        "deliver": deliver,
        "fingerprint": fingerprint,
        "effective_severity": effective_severity,
        "base_severity": escalation["base_severity"],
        "escalated": escalation["escalated"],
        "suppressed_by": suppressed_by or None,
        "channels": escalation["channels"] if deliver else [],
        "deferred_channels": escalation["channels"] if quiet_suppressed else [],
        "in_quiet_hours": in_quiet,
        "reasons": reasons,
        "timestamp": event_ts.isoformat(),
    }


def format_payload(arguments: dict[str, Any]) -> dict[str, Any]:
    """Render structured alert notification payload in json, markdown, or plain text."""
    alert = arguments.get("alert")
    if not isinstance(alert, dict):
        raise ValueError("alert must be an object")
    title = str(alert.get("title", "")).strip()
    if not title:
        raise ValueError("alert.title is required")

    fmt = str(arguments.get("format", "json")).strip().lower()
    if fmt not in ("json", "markdown", "plain"):
        raise ValueError(f"Unsupported format: {fmt!r}")

    severity = _normalize_severity(alert.get("severity", "info"))
    status = str(alert.get("status", "completed"))
    task_id = str(alert.get("task_id", "n/a"))
    summary = str(alert.get("summary", "")).strip()
    source = str(alert.get("source", "superai"))
    timestamp = str(alert.get("timestamp", ""))
    channels = [str(c) for c in (arguments.get("channels") or DEFAULT_CHANNEL_MAP[severity])]

    if fmt == "json":
        payload_body: Any = {
            "plugin": PLUGIN_ID,
            "severity": severity.upper(),
            "status": status,
            "task_id": task_id,
            "source": source,
            "title": title,
            "summary": summary,
            "timestamp": timestamp,
            "channels": channels,
        }
        rendered = json.dumps(payload_body, ensure_ascii=False, indent=2)
    elif fmt == "markdown":
        lines = [
            f"### [{severity.upper()}] {title}",
            f"- **Task ID**: `{task_id}`",
            f"- **Status**: `{status}`",
            f"- **Source**: `{source}`",
        ]
        if timestamp:
            lines.append(f"- **Timestamp**: `{timestamp}`")
        if channels:
            lines.append(f"- **Channels**: {', '.join(f'`{c}`' for c in channels)}")
        if summary:
            lines.extend(["", summary])
        rendered = "\n".join(lines)
        payload_body = rendered
    else:
        parts = [
            f"[{severity.upper()}] {title}",
            f"Task: {task_id} | Status: {status} | Source: {source}",
        ]
        if timestamp:
            parts.append(f"Time: {timestamp}")
        if channels:
            parts.append(f"Channels: {', '.join(channels)}")
        if summary:
            parts.append(summary)
        rendered = "\n".join(parts)
        payload_body = rendered

    return {
        "format": fmt,
        "severity": severity,
        "channels": channels,
        "payload": payload_body,
        "rendered": rendered,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Dispatch MCP tool invocation."""
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "route_alert":
            return {"ok": True, "result": route_alert(arguments)}
        if tool_name == "evaluate_escalation":
            return {"ok": True, "result": evaluate_escalation(arguments)}
        if tool_name == "format_payload":
            return {"ok": True, "result": format_payload(arguments)}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Task Alert Hub CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    result = handle_tool(args.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
