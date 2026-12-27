"""Pure-stdlib on-call escalation tree, coverage-gap, and alert-fatigue simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PLUGIN_ID = "superai-escalation-path-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_coverage",
        "description": "Compute 24x7 coverage gaps, SPOF hours, and redundancy across layered schedules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "object"}},
                "window_start": {"type": "string"},
                "window_end": {"type": "string"},
                "overrides": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["layers", "window_start", "window_end"],
        },
    },
    {
        "name": "simulate_escalation",
        "description": "Simulate an alert walking through layered escalation timeouts until ack or breach.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "object"}},
                "alert_time": {"type": "string"},
                "ack_by": {"type": "string"},
                "overrides": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["layers", "alert_time"],
        },
    },
    {
        "name": "measure_alert_fatigue",
        "description": "Measure per-responder page load, off-hours share, and fairness imbalance across alerts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "layers": {"type": "array", "items": {"type": "object"}},
                "overrides": {"type": "array", "items": {"type": "object"}},
                "fatigue_threshold": {"type": "integer"},
            },
            "required": ["alerts", "layers"],
        },
    },
    {
        "name": "resolve_oncall_at",
        "description": "Resolve active on-call responders across all layers at a timestamp and timezone.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "layers": {"type": "array", "items": {"type": "object"}},
                "target_time": {"type": "string"},
                "timezone_name": {"type": "string"},
                "overrides": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["layers", "target_time"],
        },
    },
    {
        "name": "balance_rotation",
        "description": "Generate a balanced round-robin on-call rotation schedule across team members.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "members": {"type": "array", "items": {"type": "string"}},
                "window_days": {"type": "integer"},
                "shift_days": {"type": "integer"},
                "start_date": {"type": "string"},
            },
            "required": ["members"],
        },
    },
]


def _parse_iso(ts: str) -> datetime:
    if not isinstance(ts, str) or not ts.strip():
        raise ValueError(f"Invalid timestamp: {ts!r}")
    dt = datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _get_zone(tz_name: str) -> timezone | ZoneInfo:
    name = (tz_name or "UTC").strip()
    if name.upper() == "UTC":
        return timezone.utc
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown timezone: {tz_name!r}") from exc


def _active_in_layer(layer: dict[str, Any], instant: datetime, overrides: list[dict[str, Any]]) -> list[str]:
    layer_name = str(layer.get("name", "layer"))
    # Check overrides first (explicit override takes precedence for that layer)
    for ov in overrides:
        if ov.get("layer") and str(ov["layer"]) != layer_name:
            continue
        ov_start = _parse_iso(str(ov["start"]))
        ov_end = _parse_iso(str(ov["end"]))
        if ov_start <= instant < ov_end:
            responder = ov.get("responder")
            if responder is None or str(responder).strip() == "":
                return []
            return [str(responder).strip()]

    responders: list[str] = []
    # Explicit shifts
    for shift in layer.get("shifts", []) or []:
        s_start = _parse_iso(str(shift["start"]))
        s_end = _parse_iso(str(shift["end"]))
        if s_start <= instant < s_end:
            who = str(shift.get("responder", "")).strip()
            if who and who not in responders:
                responders.append(who)

    # Repeating rotation support
    rot = layer.get("rotation")
    if isinstance(rot, dict) and rot.get("members"):
        members = [str(m).strip() for m in rot["members"] if str(m).strip()]
        handoff_days = max(1, int(rot.get("handoff_days", 7)))
        anchor = _parse_iso(str(rot.get("anchor_start", "2026-01-01T00:00:00Z")))
        if members and instant >= anchor:
            elapsed_days = (instant - anchor).total_seconds() / 86400.0
            slot = int(elapsed_days // handoff_days) % len(members)
            who = members[slot]
            if who not in responders:
                responders.append(who)

    return responders


def _collapse_ranges(hours: list[datetime]) -> list[dict[str, Any]]:
    if not hours:
        return []
    ranges: list[dict[str, Any]] = []
    start = hours[0]
    prev = hours[0]
    for cur in hours[1:]:
        if cur == prev + timedelta(hours=1):
            prev = cur
        else:
            ranges.append({
                "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "end": (prev + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "hours": int((prev - start).total_seconds() // 3600) + 1,
            })
            start = cur
            prev = cur
    ranges.append({
        "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end": (prev + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hours": int((prev - start).total_seconds() // 3600) + 1,
    })
    return ranges


def resolve_oncall_at(
    layers: list[dict[str, Any]],
    target_time: str,
    timezone_name: str = "UTC",
    overrides: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Resolve active on-call responders across all escalation layers at a timestamp."""
    if not isinstance(layers, list) or not layers:
        raise ValueError("layers must be a non-empty list")
    instant = _parse_iso(target_time)
    tz = _get_zone(timezone_name)
    ov_list = overrides if isinstance(overrides, list) else []

    layer_results: list[dict[str, Any]] = []
    unique_people: list[str] = []
    for idx, layer in enumerate(layers):
        name = str(layer.get("name", f"L{idx + 1}"))
        active = _active_in_layer(layer, instant, ov_list)
        for person in active:
            if person not in unique_people:
                unique_people.append(person)
        layer_results.append({
            "layer": name,
            "timeout_minutes": int(layer.get("timeout_minutes", 15)),
            "responders": active,
        })

    return {
        "utc_time": instant.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "local_time": instant.astimezone(tz).isoformat(),
        "timezone": timezone_name,
        "layers": layer_results,
        "unique_responders": unique_people,
        "covered": bool(unique_people),
    }


def analyze_coverage(
    layers: list[dict[str, Any]],
    window_start: str,
    window_end: str,
    overrides: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute hourly 24x7 coverage gaps, SPOF hours, and redundancy ratio."""
    if not isinstance(layers, list) or not layers:
        raise ValueError("layers must be a non-empty list")
    start_dt = _parse_iso(window_start)
    end_dt = _parse_iso(window_end)
    if end_dt <= start_dt:
        raise ValueError("window_end must be after window_start")
    total_hours = int((end_dt - start_dt).total_seconds() // 3600)
    if total_hours <= 0 or total_hours > 24 * 90:
        raise ValueError("Coverage window must be between 1 hour and 90 days")

    ov_list = overrides if isinstance(overrides, list) else []
    gap_hours: list[datetime] = []
    spof_hours: list[datetime] = []
    redundant_hours = 0
    hours_by_person: dict[str, int] = {}

    for offset in range(total_hours):
        cur = start_dt + timedelta(hours=offset)
        distinct: set[str] = set()
        for layer in layers:
            distinct.update(_active_in_layer(layer, cur, ov_list))
        for person in distinct:
            hours_by_person[person] = hours_by_person.get(person, 0) + 1
        if len(distinct) == 0:
            gap_hours.append(cur)
        elif len(distinct) == 1:
            spof_hours.append(cur)
        else:
            redundant_hours += 1

    covered_hours = total_hours - len(gap_hours)
    return {
        "total_hours": total_hours,
        "covered_hours": covered_hours,
        "coverage_pct": round((covered_hours / total_hours) * 100.0, 2),
        "gap_hour_count": len(gap_hours),
        "gap_ranges": _collapse_ranges(gap_hours),
        "spof_hour_count": len(spof_hours),
        "spof_ranges": _collapse_ranges(spof_hours),
        "redundant_hours": redundant_hours,
        "redundancy_pct": round((redundant_hours / total_hours) * 100.0, 2),
        "hours_per_responder": dict(sorted(hours_by_person.items())),
    }


def simulate_escalation(
    layers: list[dict[str, Any]],
    alert_time: str,
    ack_by: str | None = None,
    overrides: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Trace an alert stepping through escalation layers until ack or breach."""
    if not isinstance(layers, list) or not layers:
        raise ValueError("layers must be a non-empty list")
    start = _parse_iso(alert_time)
    ov_list = overrides if isinstance(overrides, list) else []
    target_ack = (ack_by or "").strip()

    elapsed_min = 0
    trace: list[dict[str, Any]] = []
    acknowledged = False
    acked_at_min: int | None = None
    acked_layer: str | None = None

    for idx, layer in enumerate(layers):
        layer_name = str(layer.get("name", f"L{idx + 1}"))
        timeout = max(1, int(layer.get("timeout_minutes", 15)))
        step_time = start + timedelta(minutes=elapsed_min)
        responders = _active_in_layer(layer, step_time, ov_list)
        step_entry: dict[str, Any] = {
            "layer": layer_name,
            "minute_offset": elapsed_min,
            "time": step_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "paged": responders,
            "timeout_minutes": timeout,
            "status": "skipped_empty" if not responders else "notified",
        }
        trace.append(step_entry)
        if target_ack and target_ack in responders:
            step_entry["status"] = "acknowledged"
            acknowledged = True
            acked_at_min = elapsed_min
            acked_layer = layer_name
            break
        elapsed_min += timeout

    return {
        "alert_time": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "acknowledged": acknowledged,
        "acked_by": target_ack if acknowledged else None,
        "acked_layer": acked_layer,
        "time_to_ack_minutes": acked_at_min,
        "outcome": "acknowledged" if acknowledged else "unacknowledged_breach",
        "trace": trace,
    }


def measure_alert_fatigue(
    alerts: list[dict[str, Any]],
    layers: list[dict[str, Any]],
    overrides: list[dict[str, Any]] | None = None,
    fatigue_threshold: int = 5,
) -> dict[str, Any]:
    """Measure per-responder page burden, off-hours share, and imbalance."""
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list of alert objects")
    if fatigue_threshold < 1:
        raise ValueError("fatigue_threshold must be >= 1")
    ov_list = overrides if isinstance(overrides, list) else []

    stats: dict[str, dict[str, Any]] = {}
    unrouted = 0
    for alert in alerts:
        if not isinstance(alert, dict):
            continue
        ts = _parse_iso(str(alert["time"]))
        is_off_hours = ts.weekday() >= 5 or ts.hour < 9 or ts.hour >= 18
        primary_layer = layers[0]
        responders = _active_in_layer(primary_layer, ts, ov_list)
        if not responders:
            # Escalate to fallback layer if primary is empty
            for fallback in layers[1:]:
                responders = _active_in_layer(fallback, ts, ov_list)
                if responders:
                    break
        if not responders:
            unrouted += 1
            continue
        for who in responders:
            entry = stats.setdefault(who, {"total_pages": 0, "off_hours_pages": 0})
            entry["total_pages"] += 1
            if is_off_hours:
                entry["off_hours_pages"] += 1

    counts = [v["total_pages"] for v in stats.values()]
    fatigued: list[str] = []
    for who, entry in stats.items():
        entry["off_hours_pct"] = round((entry["off_hours_pages"] / entry["total_pages"]) * 100.0, 1)
        if entry["total_pages"] >= fatigue_threshold:
            fatigued.append(who)

    cv = 0.0
    if counts:
        mean = sum(counts) / len(counts)
        std = math.sqrt(sum((x - mean) ** 2 for x in counts) / len(counts))
        cv = round((std / mean) if mean > 0 else 0.0, 3)

    return {
        "total_alerts": len(alerts),
        "unrouted_alerts": unrouted,
        "responder_stats": dict(sorted(stats.items())),
        "fatigued_responders": sorted(fatigued),
        "fatigue_threshold": fatigue_threshold,
        "imbalance_cv": cv,
    }


def balance_rotation(
    members: list[str],
    window_days: int = 28,
    shift_days: int = 7,
    start_date: str = "2026-12-01",
) -> dict[str, Any]:
    """Generate a balanced round-robin on-call rotation schedule."""
    if not isinstance(members, list) or not members:
        raise ValueError("members must be a non-empty list")
    clean_members = [str(m).strip() for m in members if str(m).strip()]
    if not clean_members:
        raise ValueError("members must contain non-empty names")
    if window_days < 1 or shift_days < 1:
        raise ValueError("window_days and shift_days must be positive")

    start_dt = _parse_iso(start_date if "T" in start_date else f"{start_date}T00:00:00Z")
    shifts: list[dict[str, Any]] = []
    hours_map = {m: 0 for m in clean_members}
    weekend_map = {m: 0 for m in clean_members}

    elapsed = 0
    idx = 0
    while elapsed < window_days:
        dur = min(shift_days, window_days - elapsed)
        s_start = start_dt + timedelta(days=elapsed)
        s_end = s_start + timedelta(days=dur)
        weekend_days = sum(1 for d in range(dur) if (s_start + timedelta(days=d)).weekday() >= 5)
        # Pick member with lowest total hours, tie-break by lowest weekend days
        chosen = min(clean_members, key=lambda m: (hours_map[m], weekend_map[m], clean_members.index(m)))
        shifts.append({
            "index": idx + 1,
            "responder": chosen,
            "start": s_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end": s_end.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "days": dur,
            "weekend_days": weekend_days,
        })
        hours_map[chosen] += dur * 24
        weekend_map[chosen] += weekend_days
        elapsed += dur
        idx += 1

    return {
        "members": clean_members,
        "window_days": window_days,
        "shift_count": len(shifts),
        "shifts": shifts,
        "hours_per_member": hours_map,
        "weekend_days_per_member": weekend_map,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "analyze_coverage":
            res = analyze_coverage(args["layers"], args["window_start"], args["window_end"], args.get("overrides"))
        elif tool_name == "simulate_escalation":
            res = simulate_escalation(args["layers"], args["alert_time"], args.get("ack_by"), args.get("overrides"))
        elif tool_name == "measure_alert_fatigue":
            res = measure_alert_fatigue(
                args["alerts"],
                args["layers"],
                args.get("overrides"),
                int(args.get("fatigue_threshold", 5)),
            )
        elif tool_name == "resolve_oncall_at":
            res = resolve_oncall_at(
                args["layers"],
                args["target_time"],
                str(args.get("timezone_name", "UTC")),
                args.get("overrides"),
            )
        elif tool_name == "balance_rotation":
            res = balance_rotation(
                args["members"],
                int(args.get("window_days", 28)),
                int(args.get("shift_days", 7)),
                str(args.get("start_date", "2026-12-01")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="On-call escalation path simulator")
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
