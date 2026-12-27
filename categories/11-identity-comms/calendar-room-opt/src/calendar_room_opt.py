"""Pure-stdlib meeting-room and AV resource scheduler and optimizer."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-calendar-room-opt"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "assign_rooms",
        "description": "Bin-pack bookings into rooms honoring capacity, AV equipment, floor preference, and buffer minutes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rooms": {"type": "array", "items": {"type": "object"}},
                "bookings": {"type": "array", "items": {"type": "object"}},
                "buffer_minutes": {"type": "integer", "minimum": 0},
                "strategy": {"type": "string", "enum": ["best_fit", "pack_tight", "first_fit"]},
            },
            "required": ["rooms", "bookings"],
        },
    },
    {
        "name": "detect_room_conflicts",
        "description": "Detect overlapping reservations and buffer-window violations per room and host.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bookings": {"type": "array", "items": {"type": "object"}},
                "buffer_minutes": {"type": "integer", "minimum": 0},
            },
            "required": ["bookings"],
        },
    },
    {
        "name": "analyze_fragmentation",
        "description": "Analyze room utilization, gap counts, unusable short slots, and largest free blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rooms": {"type": "array", "items": {"type": "object"}},
                "bookings": {"type": "array", "items": {"type": "object"}},
                "day_start": {"type": "string"},
                "day_end": {"type": "string"},
                "min_usable_gap": {"type": "integer", "minimum": 1},
            },
            "required": ["rooms", "bookings"],
        },
    },
    {
        "name": "suggest_room_relocations",
        "description": "Suggest targeted room moves to resolve conflicts or free oversized conference rooms.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rooms": {"type": "array", "items": {"type": "object"}},
                "bookings": {"type": "array", "items": {"type": "object"}},
                "buffer_minutes": {"type": "integer", "minimum": 0},
                "oversize_ratio": {"type": "number", "minimum": 1.1},
            },
            "required": ["rooms", "bookings"],
        },
    },
    {
        "name": "render_schedule_markdown",
        "description": "Render a clean Markdown room schedule and utilization report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rooms": {"type": "array", "items": {"type": "object"}},
                "bookings": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "day_start": {"type": "string"},
                "day_end": {"type": "string"},
                "buffer_minutes": {"type": "integer", "minimum": 0},
            },
            "required": ["rooms", "bookings"],
        },
    },
]


def _parse_hhmm(value: str) -> int:
    text = str(value).strip()
    parts = text.split(":")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f"Invalid HH:MM time value: '{value}'")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 24 and 0 <= minute <= 59) or (hour == 24 and minute > 0):
        raise ValueError(f"Out-of-range HH:MM time value: '{value}'")
    return hour * 60 + minute


def _fmt_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _norm_equip(raw: Any) -> set[str]:
    if not raw:
        return set()
    return {str(item).strip().lower() for item in raw if str(item).strip()}


def _normalize_rooms(rooms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(rooms, list) or not rooms:
        raise ValueError("rooms must be a non-empty list")
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for idx, room in enumerate(rooms):
        if not isinstance(room, dict):
            raise ValueError(f"room at index {idx} must be an object")
        rid = str(room.get("id", "")).strip()
        if not rid or rid in seen:
            raise ValueError(f"room at index {idx} requires a unique non-empty 'id'")
        cap = int(room.get("capacity", 0))
        if cap <= 0:
            raise ValueError(f"room '{rid}' capacity must be positive")
        seen.add(rid)
        out.append({
            "id": rid,
            "capacity": cap,
            "equipment": _norm_equip(room.get("equipment")),
            "floor": room.get("floor"),
            "zone": str(room.get("zone", "")).strip(),
        })
    return out


def _normalize_bookings(bookings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(bookings, list):
        raise ValueError("bookings must be a list")
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(bookings):
        if not isinstance(item, dict):
            raise ValueError(f"booking at index {idx} must be an object")
        bid = str(item.get("id", "")).strip()
        if not bid:
            raise ValueError(f"booking at index {idx} requires non-empty 'id'")
        start_m = _parse_hhmm(item.get("start", ""))
        end_m = _parse_hhmm(item.get("end", ""))
        if start_m >= end_m:
            raise ValueError(f"booking '{bid}' start must be before end")
        attendees = int(item.get("attendees", 1))
        if attendees <= 0:
            raise ValueError(f"booking '{bid}' attendees must be positive")
        out.append({
            "id": bid,
            "title": str(item.get("title", bid)).strip(),
            "start": _fmt_hhmm(start_m),
            "end": _fmt_hhmm(end_m),
            "start_m": start_m,
            "end_m": end_m,
            "duration": end_m - start_m,
            "attendees": attendees,
            "equipment": _norm_equip(item.get("equipment")),
            "preferred_floor": item.get("preferred_floor"),
            "host": str(item.get("host", "")).strip(),
            "room_id": str(item.get("room_id", "")).strip(),
            "priority": int(item.get("priority", 1)),
        })
    return out


def _overlaps(a_start: int, a_end: int, b_start: int, b_end: int, buf: int) -> bool:
    return a_start < (b_end + buf) and b_start < (a_end + buf)


def _gap_penalty(existing: list[dict[str, Any]], start_m: int, end_m: int, buf: int) -> int:
    penalty = 0
    for item in existing:
        if item["end_m"] <= start_m:
            gap = start_m - item["end_m"] - buf
            if 0 < gap < 30:
                penalty += 30 - gap
        elif end_m <= item["start_m"]:
            gap = item["start_m"] - end_m - buf
            if 0 < gap < 30:
                penalty += 30 - gap
    return penalty


def _failure_reason(booking: dict[str, Any], rooms: list[dict[str, Any]]) -> str:
    cap_ok = [r for r in rooms if r["capacity"] >= booking["attendees"]]
    if not cap_ok:
        return "insufficient_capacity"
    eq_ok = [r for r in cap_ok if booking["equipment"].issubset(r["equipment"])]
    if not eq_ok:
        return "missing_equipment"
    return "no_available_slot"


def assign_rooms(
    rooms: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    buffer_minutes: int = 0,
    strategy: str = "best_fit",
) -> dict[str, Any]:
    """Assign bookings to eligible rooms respecting capacity, AV equipment, and buffer gaps."""
    buf = int(buffer_minutes)
    if buf < 0:
        raise ValueError("buffer_minutes cannot be negative")
    if strategy not in {"best_fit", "pack_tight", "first_fit"}:
        raise ValueError(f"Unsupported strategy: '{strategy}'")
    norm_rooms = _normalize_rooms(rooms)
    norm_bookings = _normalize_bookings(bookings)
    ordered = sorted(norm_bookings, key=lambda b: (-b["priority"], b["start_m"], -b["duration"], b["id"]))

    occupancy: dict[str, list[dict[str, Any]]] = {r["id"]: [] for r in norm_rooms}
    assignments: list[dict[str, Any]] = []
    unassigned: list[dict[str, Any]] = []
    total_waste = 0

    for booking in ordered:
        candidates: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        for room in norm_rooms:
            if room["capacity"] < booking["attendees"]:
                continue
            if not booking["equipment"].issubset(room["equipment"]):
                continue
            booked = occupancy[room["id"]]
            if any(_overlaps(booking["start_m"], booking["end_m"], b["start_m"], b["end_m"], buf) for b in booked):
                continue
            waste = room["capacity"] - booking["attendees"]
            g_pen = _gap_penalty(booked, booking["start_m"], booking["end_m"], buf)
            f_pen = 0 if booking["preferred_floor"] is None or room["floor"] == booking["preferred_floor"] else 1
            extra_eq = len(room["equipment"] - booking["equipment"])
            if strategy == "best_fit":
                score: tuple[Any, ...] = (waste, g_pen, f_pen, extra_eq, room["id"])
            elif strategy == "pack_tight":
                score = (g_pen, waste, f_pen, extra_eq, room["id"])
            else:
                score = (f_pen, room["id"])
            candidates.append((score, room))

        if not candidates:
            unassigned.append({
                "booking_id": booking["id"],
                "start": booking["start"],
                "end": booking["end"],
                "attendees": booking["attendees"],
                "reason": _failure_reason(booking, norm_rooms),
            })
            continue

        candidates.sort(key=lambda pair: pair[0])
        chosen = candidates[0][1]
        occupancy[chosen["id"]].append(booking)
        wasted = chosen["capacity"] - booking["attendees"]
        total_waste += wasted
        assignments.append({
            "booking_id": booking["id"],
            "room_id": chosen["id"],
            "start": booking["start"],
            "end": booking["end"],
            "attendees": booking["attendees"],
            "room_capacity": chosen["capacity"],
            "wasted_seats": wasted,
        })

    return {
        "strategy": strategy,
        "buffer_minutes": buf,
        "total_bookings": len(norm_bookings),
        "assigned_count": len(assignments),
        "unassigned_count": len(unassigned),
        "total_wasted_seats": total_waste,
        "assignments": assignments,
        "unassigned": unassigned,
    }


def detect_room_conflicts(bookings: list[dict[str, Any]], buffer_minutes: int = 0) -> dict[str, Any]:
    """Detect overlapping bookings and buffer-window violations per room and host."""
    buf = int(buffer_minutes)
    if buf < 0:
        raise ValueError("buffer_minutes cannot be negative")
    norm = _normalize_bookings(bookings)
    conflicts: list[dict[str, Any]] = []

    def _scan(scope: str, groups: dict[str, list[dict[str, Any]]]) -> None:
        for key in sorted(groups):
            items = sorted(groups[key], key=lambda b: (b["start_m"], b["end_m"], b["id"]))
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    a, b = items[i], items[j]
                    if a["start_m"] < b["end_m"] and b["start_m"] < a["end_m"]:
                        ctype = "overlap"
                        gap = -(min(a["end_m"], b["end_m"]) - max(a["start_m"], b["start_m"]))
                    elif buf > 0 and _overlaps(a["start_m"], a["end_m"], b["start_m"], b["end_m"], buf):
                        ctype = "buffer_violation"
                        gap = max(b["start_m"] - a["end_m"], a["start_m"] - b["end_m"])
                    else:
                        continue
                    conflicts.append({
                        "scope": scope,
                        "resource": key,
                        "type": ctype,
                        "booking_a": a["id"],
                        "booking_b": b["id"],
                        "gap_minutes": gap,
                    })

    by_room: dict[str, list[dict[str, Any]]] = {}
    by_host: dict[str, list[dict[str, Any]]] = {}
    for item in norm:
        if item["room_id"]:
            by_room.setdefault(item["room_id"], []).append(item)
        if item["host"]:
            by_host.setdefault(item["host"], []).append(item)

    _scan("room", by_room)
    _scan("host", by_host)

    return {
        "buffer_minutes": buf,
        "conflict_count": len(conflicts),
        "has_conflicts": len(conflicts) > 0,
        "conflicts": conflicts,
    }


def analyze_fragmentation(
    rooms: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    day_start: str = "08:00",
    day_end: str = "18:00",
    min_usable_gap: int = 30,
) -> dict[str, Any]:
    """Compute utilization, free gaps, unusable short slots, and fragmentation metrics."""
    ds = _parse_hhmm(day_start)
    de = _parse_hhmm(day_end)
    if ds >= de:
        raise ValueError("day_start must be before day_end")
    min_gap = int(min_usable_gap)
    if min_gap <= 0:
        raise ValueError("min_usable_gap must be positive")
    norm_rooms = _normalize_rooms(rooms)
    norm_bookings = _normalize_bookings(bookings)
    window = de - ds

    by_room: dict[str, list[tuple[int, int]]] = {r["id"]: [] for r in norm_rooms}
    for b in norm_bookings:
        if b["room_id"] in by_room:
            cs, ce = max(b["start_m"], ds), min(b["end_m"], de)
            if cs < ce:
                by_room[b["room_id"]].append((cs, ce))

    room_stats: list[dict[str, Any]] = []
    total_booked = 0
    total_unusable = 0

    for room in norm_rooms:
        intervals = sorted(by_room[room["id"]])
        merged: list[tuple[int, int]] = []
        for s, e in intervals:
            if not merged or s > merged[-1][1]:
                merged.append((s, e))
            else:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))

        booked_min = sum(e - s for s, e in merged)
        gaps: list[dict[str, Any]] = []
        cursor = ds
        for s, e in merged:
            if s > cursor:
                gaps.append({"start": _fmt_hhmm(cursor), "end": _fmt_hhmm(s), "minutes": s - cursor})
            cursor = e
        if cursor < de:
            gaps.append({"start": _fmt_hhmm(cursor), "end": _fmt_hhmm(de), "minutes": de - cursor})

        unusable = [g for g in gaps if g["minutes"] < min_gap]
        largest = max((g["minutes"] for g in gaps), default=0)
        free_min = window - booked_min
        frag_idx = round(sum(g["minutes"] for g in unusable) / free_min, 3) if free_min > 0 else 0.0
        total_booked += booked_min
        total_unusable += len(unusable)
        room_stats.append({
            "room_id": room["id"],
            "booked_minutes": booked_min,
            "free_minutes": free_min,
            "utilization_pct": round((booked_min / window) * 100.0, 2),
            "gap_count": len(gaps),
            "unusable_gap_count": len(unusable),
            "largest_free_block": largest,
            "fragmentation_index": frag_idx,
            "gaps": gaps,
        })

    avg_util = round((total_booked / (window * len(norm_rooms))) * 100.0, 2)
    return {
        "day_window": f"{_fmt_hhmm(ds)}-{_fmt_hhmm(de)}",
        "min_usable_gap": min_gap,
        "average_utilization_pct": avg_util,
        "total_unusable_gaps": total_unusable,
        "rooms": room_stats,
    }


def suggest_room_relocations(
    rooms: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    buffer_minutes: int = 0,
    oversize_ratio: float = 2.0,
) -> dict[str, Any]:
    """Recommend targeted moves to clear room conflicts or reclaim oversized rooms."""
    buf = int(buffer_minutes)
    ratio = float(oversize_ratio)
    if ratio < 1.1:
        raise ValueError("oversize_ratio must be >= 1.1")
    norm_rooms = _normalize_rooms(rooms)
    room_map = {r["id"]: r for r in norm_rooms}
    norm_bookings = _normalize_bookings(bookings)
    conflict_report = detect_room_conflicts(bookings, buffer_minutes=buf)

    conflict_ids: set[str] = set()
    for c in conflict_report["conflicts"]:
        if c["scope"] == "room":
            conflict_ids.add(c["booking_b"])

    occupancy: dict[str, list[dict[str, Any]]] = {r["id"]: [] for r in norm_rooms}
    for b in norm_bookings:
        if b["room_id"] in occupancy:
            occupancy[b["room_id"]].append(b)

    suggestions: list[dict[str, Any]] = []
    for b in norm_bookings:
        cur_id = b["room_id"]
        if cur_id not in room_map:
            continue
        cur_room = room_map[cur_id]
        reason = ""
        if b["id"] in conflict_ids:
            reason = "resolve_conflict"
        elif cur_room["capacity"] >= b["attendees"] * ratio:
            reason = "reclaim_oversized_room"
        else:
            continue

        candidates: list[dict[str, Any]] = []
        for cand in norm_rooms:
            if cand["id"] == cur_id:
                continue
            if cand["capacity"] < b["attendees"] or not b["equipment"].issubset(cand["equipment"]):
                continue
            if reason == "reclaim_oversized_room" and cand["capacity"] >= cur_room["capacity"]:
                continue
            if any(_overlaps(b["start_m"], b["end_m"], o["start_m"], o["end_m"], buf) for o in occupancy[cand["id"]]):
                continue
            candidates.append(cand)

        if candidates:
            candidates.sort(key=lambda r: (r["capacity"] - b["attendees"], r["id"]))
            target = candidates[0]
            suggestions.append({
                "booking_id": b["id"],
                "from_room": cur_id,
                "to_room": target["id"],
                "reason": reason,
                "seats_saved": cur_room["capacity"] - target["capacity"],
            })

    return {
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def render_schedule_markdown(
    rooms: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    title: str = "Room Schedule Report",
    day_start: str = "08:00",
    day_end: str = "18:00",
    buffer_minutes: int = 0,
) -> dict[str, Any]:
    """Render a concise Markdown summary of room bookings, conflicts, and utilization."""
    norm_rooms = _normalize_rooms(rooms)
    norm_bookings = _normalize_bookings(bookings)
    frag = analyze_fragmentation(rooms, bookings, day_start=day_start, day_end=day_end)
    conflicts = detect_room_conflicts(bookings, buffer_minutes=buffer_minutes)
    frag_map = {r["room_id"]: r for r in frag["rooms"]}

    lines = [
        f"# {title}",
        "",
        f"- Window: {frag['day_window']} | Avg Utilization: {frag['average_utilization_pct']}% | Conflicts: {conflicts['conflict_count']}",
        "",
        "| Room | Capacity | Utilization | Unusable Gaps | Bookings |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    by_room: dict[str, list[dict[str, Any]]] = {r["id"]: [] for r in norm_rooms}
    for b in norm_bookings:
        if b["room_id"] in by_room:
            by_room[b["room_id"]].append(b)
    for r in norm_rooms:
        st = frag_map[r["id"]]
        items = sorted(by_room[r["id"]], key=lambda x: (x["start_m"], x["id"]))
        summary = ", ".join(f"{b['id']} ({b['start']}-{b['end']})" for b in items) or "-"
        lines.append(
            f"| {r['id']} | {r['capacity']} | {st['utilization_pct']}% | {st['unusable_gap_count']} | {summary} |"
        )
    return {"format": "markdown", "content": "\n".join(lines), "room_count": len(norm_rooms)}


_HANDLERS = {
    "assign_rooms": assign_rooms,
    "detect_room_conflicts": detect_room_conflicts,
    "analyze_fragmentation": analyze_fragmentation,
    "suggest_room_relocations": suggest_room_relocations,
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
    parser = argparse.ArgumentParser(description="Meeting-room and AV resource scheduler")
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
