"""Pure-stdlib RFC 5545 .ics calendar snapshot differ and changelog generator."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from typing import Any

PLUGIN_ID = "superai-calendar-ics-diff"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_ics_events",
        "description": "Parse raw RFC 5545 .ics text into structured VEVENT entries keyed by UID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ics_text": {"type": "string"},
            },
            "required": ["ics_text"],
        },
    },
    {
        "name": "diff_ics_calendars",
        "description": "Compare two .ics snapshots for added, removed, cancelled, rescheduled, and updated events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_ics": {"type": "string"},
                "new_ics": {"type": "string"},
            },
            "required": ["old_ics", "new_ics"],
        },
    },
    {
        "name": "summarize_time_shifts",
        "description": "Calculate exact start-time shifts and duration deltas in minutes for rescheduled events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_ics": {"type": "string"},
                "new_ics": {"type": "string"},
            },
            "required": ["old_ics", "new_ics"],
        },
    },
    {
        "name": "detect_attendee_churn",
        "description": "Report added and removed attendees per matched event UID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_ics": {"type": "string"},
                "new_ics": {"type": "string"},
            },
            "required": ["old_ics", "new_ics"],
        },
    },
    {
        "name": "render_diff_markdown",
        "description": "Render a concise Markdown changelog summarizing calendar snapshot differences.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_ics": {"type": "string"},
                "new_ics": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["old_ics", "new_ics"],
        },
    },
]


def _unfold_ics(text: str) -> list[str]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("ICS text must be non-empty")
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw.startswith((" ", "\t")) and lines:
            lines[-1] += raw[1:]
        elif raw.strip():
            lines.append(raw.strip())
    return lines


def _parse_ics_dt(raw: str) -> datetime | None:
    s = raw.strip().rstrip("Z")
    for fmt in ("%Y%m%dT%H%M%S", "%Y%m%dT%H%M", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _norm_attendee(value: str) -> str:
    val = value.strip()
    if val.lower().startswith("mailto:"):
        val = val[7:]
    return val.strip().lower()


def parse_ics_events(ics_text: str) -> dict[str, Any]:
    """Parse VEVENT components from an RFC 5545 .ics snapshot."""
    lines = _unfold_ics(ics_text)
    events: dict[str, dict[str, Any]] = {}
    cur: dict[str, Any] | None = None
    auto_idx = 1

    for line in lines:
        if line.upper() == "BEGIN:VEVENT":
            cur = {
                "uid": "",
                "summary": "",
                "dtstart": "",
                "dtend": "",
                "location": "",
                "status": "CONFIRMED",
                "sequence": 0,
                "attendees": [],
            }
            continue
        if line.upper() == "END:VEVENT" and cur is not None:
            uid = cur["uid"] or f"auto-{auto_idx}"
            auto_idx += 1
            cur["uid"] = uid
            cur["attendees"] = sorted(set(cur["attendees"]))
            events[uid] = cur
            cur = None
            continue
        if cur is None or ":" not in line:
            continue
        left, value = line.split(":", 1)
        prop = left.split(";", 1)[0].strip().upper()
        if prop == "UID":
            cur["uid"] = value.strip()
        elif prop == "SUMMARY":
            cur["summary"] = value.strip()
        elif prop == "DTSTART":
            cur["dtstart"] = value.strip()
        elif prop == "DTEND":
            cur["dtend"] = value.strip()
        elif prop == "LOCATION":
            cur["location"] = value.strip()
        elif prop == "STATUS":
            cur["status"] = value.strip().upper()
        elif prop == "SEQUENCE" and value.strip().isdigit():
            cur["sequence"] = int(value.strip())
        elif prop == "ATTENDEE":
            addr = _norm_attendee(value)
            if addr:
                cur["attendees"].append(addr)

    return {
        "event_count": len(events),
        "events": dict(sorted(events.items())),
    }


def diff_ics_calendars(old_ics: str, new_ics: str) -> dict[str, Any]:
    """Compare two .ics snapshots and classify all event-level changes."""
    old_map = parse_ics_events(old_ics)["events"]
    new_map = parse_ics_events(new_ics)["events"]
    old_uids = set(old_map)
    new_uids = set(new_map)

    added = sorted(new_uids - old_uids)
    removed = sorted(old_uids - new_uids)
    cancelled: list[str] = []
    rescheduled: list[dict[str, Any]] = []
    updated: list[dict[str, Any]] = []
    unchanged: list[str] = []

    for uid in sorted(old_uids & new_uids):
        o, n = old_map[uid], new_map[uid]
        if o["status"] != "CANCELLED" and n["status"] == "CANCELLED":
            cancelled.append(uid)
            continue
        time_changed = (o["dtstart"] != n["dtstart"] or o["dtend"] != n["dtend"])
        field_diffs: list[str] = []
        for field in ("summary", "location", "status"):
            if o[field] != n[field]:
                field_diffs.append(field)
        if o["attendees"] != n["attendees"]:
            field_diffs.append("attendees")

        if time_changed:
            rescheduled.append({
                "uid": uid,
                "summary": n["summary"] or o["summary"],
                "old_start": o["dtstart"],
                "new_start": n["dtstart"],
                "old_end": o["dtend"],
                "new_end": n["dtend"],
                "other_changes": field_diffs,
            })
        elif field_diffs:
            updated.append({"uid": uid, "summary": n["summary"] or o["summary"], "changed_fields": field_diffs})
        else:
            unchanged.append(uid)

    return {
        "counts": {
            "added": len(added),
            "removed": len(removed),
            "cancelled": len(cancelled),
            "rescheduled": len(rescheduled),
            "updated": len(updated),
            "unchanged": len(unchanged),
        },
        "added_uids": added,
        "removed_uids": removed,
        "cancelled_uids": cancelled,
        "rescheduled": rescheduled,
        "updated": updated,
        "unchanged_uids": unchanged,
    }


def summarize_time_shifts(old_ics: str, new_ics: str) -> dict[str, Any]:
    """Compute exact start-time shift and duration change in minutes."""
    diff = diff_ics_calendars(old_ics, new_ics)
    shifts: list[dict[str, Any]] = []
    for item in diff["rescheduled"]:
        os_dt, ns_dt = _parse_ics_dt(item["old_start"]), _parse_ics_dt(item["new_start"])
        oe_dt, ne_dt = _parse_ics_dt(item["old_end"]), _parse_ics_dt(item["new_end"])
        start_shift_min = int((ns_dt - os_dt).total_seconds() // 60) if (os_dt and ns_dt) else None
        old_dur = int((oe_dt - os_dt).total_seconds() // 60) if (os_dt and oe_dt) else None
        new_dur = int((ne_dt - ns_dt).total_seconds() // 60) if (ns_dt and ne_dt) else None
        dur_delta = (new_dur - old_dur) if (old_dur is not None and new_dur is not None) else None
        shifts.append({
            "uid": item["uid"],
            "summary": item["summary"],
            "start_shift_minutes": start_shift_min,
            "duration_delta_minutes": dur_delta,
        })
    return {"shift_count": len(shifts), "shifts": shifts}


def detect_attendee_churn(old_ics: str, new_ics: str) -> dict[str, Any]:
    """Report added and removed attendees per matched event UID."""
    old_map = parse_ics_events(old_ics)["events"]
    new_map = parse_ics_events(new_ics)["events"]
    rows: list[dict[str, Any]] = []
    total_added = 0
    total_removed = 0

    for uid in sorted(set(old_map) & set(new_map)):
        oset = set(old_map[uid]["attendees"])
        nset = set(new_map[uid]["attendees"])
        added = sorted(nset - oset)
        removed = sorted(oset - nset)
        if added or removed:
            total_added += len(added)
            total_removed += len(removed)
            rows.append({
                "uid": uid,
                "summary": new_map[uid]["summary"] or old_map[uid]["summary"],
                "added": added,
                "removed": removed,
                "net_delta": len(added) - len(removed),
            })

    return {
        "events_with_churn": len(rows),
        "total_added": total_added,
        "total_removed": total_removed,
        "churn": rows,
    }


def render_diff_markdown(old_ics: str, new_ics: str, title: str = "Calendar Snapshot Diff") -> dict[str, Any]:
    """Render a concise Markdown changelog comparing two .ics snapshots."""
    diff = diff_ics_calendars(old_ics, new_ics)
    c = diff["counts"]
    lines = [
        f"# {title}",
        "",
        f"- Added: {c['added']} | Removed: {c['removed']} | Cancelled: {c['cancelled']} | Rescheduled: {c['rescheduled']} | Updated: {c['updated']}",
    ]
    if diff["rescheduled"]:
        lines.extend(["", "## Rescheduled", "| UID | Summary | Old Start | New Start |", "| --- | --- | --- | --- |"])
        for r in diff["rescheduled"]:
            lines.append(f"| `{r['uid']}` | {r['summary']} | `{r['old_start']}` | `{r['new_start']}` |")
    if diff["cancelled_uids"]:
        lines.extend(["", f"- Cancelled UIDs: {', '.join(diff['cancelled_uids'])}"])
    return {"format": "markdown", "content": "\n".join(lines), "counts": c}


_HANDLERS = {
    "parse_ics_events": parse_ics_events,
    "diff_ics_calendars": diff_ics_calendars,
    "summarize_time_shifts": summarize_time_shifts,
    "detect_attendee_churn": detect_attendee_churn,
    "render_diff_markdown": render_diff_markdown,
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
    parser = argparse.ArgumentParser(description="RFC 5545 .ics calendar snapshot differ")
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
