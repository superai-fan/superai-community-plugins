"""On-Call Shift Swap & Coverage Validator (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-pager-shift-swap"


def _parse_utc(value: str) -> datetime:
    text = str(value).strip()
    if not text:
        raise ValueError("Timestamp cannot be empty.")
    norm = text[:-1] + "+00:00" if text.endswith("Z") else text
    dt = datetime.fromisoformat(norm)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _normalize_shifts(shifts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(shifts, list) or not shifts:
        raise ValueError("shifts must be a non-empty list.")
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for idx, entry in enumerate(shifts):
        if not isinstance(entry, dict):
            raise ValueError(f"Shift entry {idx} must be an object.")
        sid = str(entry.get("id", f"shift-{idx + 1}")).strip()
        if sid in seen:
            raise ValueError(f"Duplicate shift id: {sid}")
        seen.add(sid)
        owner = str(entry.get("owner", "")).strip()
        if not owner:
            raise ValueError(f"Shift '{sid}' missing owner.")
        start_dt = _parse_utc(str(entry["start"]))
        end_dt = _parse_utc(str(entry["end"]))
        if end_dt <= start_dt:
            raise ValueError(f"Shift '{sid}' end must be after start.")
        result.append(
            {
                "id": sid,
                "owner": owner,
                "layer": str(entry.get("layer", "primary")).strip().lower() or "primary",
                "start": start_dt,
                "end": end_dt,
            }
        )
    return result


def _overlaps(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return a["start"] < b["end"] and b["start"] < a["end"]


def _check_owner_constraints(
    shifts: list[dict[str, Any]],
    owner: str,
    min_rest_hours: float,
    max_consecutive_hours: float,
) -> list[dict[str, str]]:
    owned = sorted((s for s in shifts if s["owner"] == owner), key=lambda s: (s["start"], s["end"]))
    violations: list[dict[str, str]] = []
    for i in range(len(owned)):
        cur = owned[i]
        cur_hours = (cur["end"] - cur["start"]).total_seconds() / 3600.0
        if cur_hours > max_consecutive_hours:
            violations.append(
                {
                    "severity": "high",
                    "code": "shift_exceeds_max_hours",
                    "detail": f"{owner} shift '{cur['id']}' lasts {cur_hours:.1f}h (limit {max_consecutive_hours:.1f}h).",
                }
            )
        for j in range(i + 1, len(owned)):
            nxt = owned[j]
            if _overlaps(cur, nxt):
                code = "same_layer_overlap" if cur["layer"] == nxt["layer"] else "cross_layer_collision"
                violations.append(
                    {
                        "severity": "critical",
                        "code": code,
                        "detail": f"{owner} has overlapping shifts '{cur['id']}' ({cur['layer']}) and '{nxt['id']}' ({nxt['layer']}).",
                    }
                )
            else:
                gap_hours = (nxt["start"] - cur["end"]).total_seconds() / 3600.0
                if gap_hours < min_rest_hours:
                    combined = ((nxt["end"] - cur["start"]).total_seconds()) / 3600.0
                    if combined > max_consecutive_hours:
                        violations.append(
                            {
                                "severity": "high",
                                "code": "fatigue_consecutive_cap",
                                "detail": f"{owner} spans {combined:.1f}h across '{cur['id']}' and '{nxt['id']}' with only {gap_hours:.1f}h rest.",
                            }
                        )
                    elif gap_hours == 0.0:
                        violations.append(
                            {
                                "severity": "medium",
                                "code": "back_to_back_handoff",
                                "detail": f"{owner} works back-to-back shifts '{cur['id']}' and '{nxt['id']}' with zero rest gap.",
                            }
                        )
                    else:
                        violations.append(
                            {
                                "severity": "medium",
                                "code": "insufficient_rest_gap",
                                "detail": f"{owner} has only {gap_hours:.1f}h rest between '{cur['id']}' and '{nxt['id']}' (min {min_rest_hours:.1f}h).",
                            }
                        )
                break
    return violations


def check_timezone_ergonomics(
    start: str,
    end: str,
    utc_offset_hours: float = 0.0,
    wake_start_hour: int = 8,
    wake_end_hour: int = 22,
) -> dict[str, Any]:
    """Score how much of a shift overlaps with an engineer's local waking hours."""
    if not (-14.0 <= utc_offset_hours <= 14.0):
        raise ValueError("utc_offset_hours must be between -14 and 14.")
    if not (0 <= wake_start_hour < wake_end_hour <= 24):
        raise ValueError("wake_start_hour and wake_end_hour must satisfy 0 <= start < end <= 24.")
    s_dt = _parse_utc(start)
    e_dt = _parse_utc(end)
    if e_dt <= s_dt:
        raise ValueError("end must be after start.")

    tz = timezone(timedelta(hours=utc_offset_hours))
    total_minutes = 0
    awake_minutes = 0
    cursor = s_dt
    step = timedelta(minutes=30)
    while cursor < e_dt:
        nxt = min(e_dt, cursor + step)
        mins = (nxt - cursor).total_seconds() / 60.0
        local_hour = cursor.astimezone(tz).hour
        total_minutes += mins
        if wake_start_hour <= local_hour < wake_end_hour:
            awake_minutes += mins
        cursor = nxt

    awake_pct = round((awake_minutes / total_minutes) * 100.0, 2) if total_minutes else 0.0
    sleep_pct = round(100.0 - awake_pct, 2)
    rating = "comfortable" if awake_pct >= 75.0 else ("mixed" if awake_pct >= 40.0 else "night_heavy")
    return {
        "utc_offset_hours": utc_offset_hours,
        "total_hours": round(total_minutes / 60.0, 2),
        "awake_hours": round(awake_minutes / 60.0, 2),
        "awake_share_pct": awake_pct,
        "sleep_share_pct": sleep_pct,
        "rating": rating,
    }


def validate_shift_swap(
    shifts: list[dict[str, Any]],
    shift_id: str,
    new_owner: str,
    min_rest_hours: float = 8.0,
    max_consecutive_hours: float = 48.0,
    owner_offsets: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Validate reassigning shift_id to new_owner against fatigue, overlap, and timezone rules."""
    if min_rest_hours < 0 or max_consecutive_hours <= 0:
        raise ValueError("Rest/consecutive hour thresholds must be valid positive numbers.")
    new_owner = str(new_owner).strip()
    if not new_owner:
        raise ValueError("new_owner cannot be empty.")
    schedule = _normalize_shifts(shifts)
    target = next((s for s in schedule if s["id"] == shift_id), None)
    if target is None:
        raise ValueError(f"Shift id not found: {shift_id}")
    old_owner = target["owner"]
    if old_owner == new_owner:
        return {
            "approved": True,
            "shift_id": shift_id,
            "old_owner": old_owner,
            "new_owner": new_owner,
            "violations": [],
            "warnings": ["Proposed new_owner matches current owner; no change needed."],
            "timezone_check": None,
        }

    simulated = [
        {**s, "owner": new_owner if s["id"] == shift_id else s["owner"]}
        for s in schedule
    ]
    violations = _check_owner_constraints(simulated, new_owner, min_rest_hours, max_consecutive_hours)
    warnings: list[str] = []
    tz_check = None
    if owner_offsets and new_owner in owner_offsets:
        tz_check = check_timezone_ergonomics(
            target["start"].isoformat(),
            target["end"].isoformat(),
            utc_offset_hours=float(owner_offsets[new_owner]),
        )
        if tz_check["rating"] == "night_heavy":
            warnings.append(
                f"Shift falls {tz_check['sleep_share_pct']}% inside {new_owner}'s local sleep hours."
            )

    blocking = any(v["severity"] in ("critical", "high") for v in violations)
    return {
        "approved": not blocking,
        "shift_id": shift_id,
        "old_owner": old_owner,
        "new_owner": new_owner,
        "violations": violations,
        "warnings": warnings,
        "timezone_check": tz_check,
    }


def audit_schedule_coverage(
    shifts: list[dict[str, Any]],
    layer: str = "primary",
) -> dict[str, Any]:
    """Scan a schedule layer for uncovered gaps, overlaps, and hours per engineer."""
    schedule = _normalize_shifts(shifts)
    layer_key = str(layer).strip().lower()
    scoped = sorted((s for s in schedule if s["layer"] == layer_key), key=lambda s: (s["start"], s["end"]))
    if not scoped:
        return {
            "layer": layer_key,
            "shift_count": 0,
            "gaps": [],
            "overlaps": [],
            "hours_by_owner": {},
            "coverage_complete": False,
        }

    gaps: list[dict[str, Any]] = []
    overlaps: list[dict[str, Any]] = []
    hours_by_owner: dict[str, float] = {}
    high_water = scoped[0]["start"]
    last_shift = scoped[0]

    for idx, shift in enumerate(scoped):
        hrs = (shift["end"] - shift["start"]).total_seconds() / 3600.0
        hours_by_owner[shift["owner"]] = round(hours_by_owner.get(shift["owner"], 0.0) + hrs, 2)
        if idx == 0:
            high_water = shift["end"]
            last_shift = shift
            continue
        if shift["start"] > high_water:
            gap_hrs = round((shift["start"] - high_water).total_seconds() / 3600.0, 2)
            gaps.append(
                {
                    "from_utc": high_water.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "to_utc": shift["start"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "gap_hours": gap_hrs,
                }
            )
        elif shift["start"] < high_water:
            ov_hrs = round((min(high_water, shift["end"]) - shift["start"]).total_seconds() / 3600.0, 2)
            overlaps.append(
                {
                    "shift_a": last_shift["id"],
                    "shift_b": shift["id"],
                    "overlap_hours": ov_hrs,
                }
            )
        if shift["end"] > high_water:
            high_water = shift["end"]
            last_shift = shift

    return {
        "layer": layer_key,
        "shift_count": len(scoped),
        "gaps": gaps,
        "overlaps": overlaps,
        "hours_by_owner": dict(sorted(hours_by_owner.items())),
        "coverage_complete": len(gaps) == 0,
    }


def suggest_swap_candidates(
    shifts: list[dict[str, Any]],
    shift_id: str,
    pool: list[str],
    min_rest_hours: float = 8.0,
    max_consecutive_hours: float = 48.0,
    owner_offsets: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Rank teammates eligible to take over shift_id without conflicts or fatigue."""
    if not isinstance(pool, list) or not pool:
        raise ValueError("pool must be a non-empty list of engineer names.")
    schedule = _normalize_shifts(shifts)
    target = next((s for s in schedule if s["id"] == shift_id), None)
    if target is None:
        raise ValueError(f"Shift id not found: {shift_id}")

    load_map: dict[str, float] = {str(p).strip(): 0.0 for p in pool if str(p).strip()}
    for s in schedule:
        if s["owner"] in load_map:
            load_map[s["owner"]] += (s["end"] - s["start"]).total_seconds() / 3600.0

    candidates: list[dict[str, Any]] = []
    for member in sorted(load_map):
        if member == target["owner"]:
            continue
        verdict = validate_shift_swap(
            shifts=shifts,
            shift_id=shift_id,
            new_owner=member,
            min_rest_hours=min_rest_hours,
            max_consecutive_hours=max_consecutive_hours,
            owner_offsets=owner_offsets,
        )
        awake_pct = verdict["timezone_check"]["awake_share_pct"] if verdict["timezone_check"] else 100.0
        candidates.append(
            {
                "candidate": member,
                "eligible": verdict["approved"],
                "violation_count": len(verdict["violations"]),
                "current_hours": round(load_map[member], 2),
                "awake_share_pct": awake_pct,
                "warnings": verdict["warnings"],
            }
        )

    candidates.sort(
        key=lambda c: (
            0 if c["eligible"] else 1,
            c["violation_count"],
            c["current_hours"],
            -c["awake_share_pct"],
            c["candidate"],
        )
    )
    return {
        "shift_id": shift_id,
        "current_owner": target["owner"],
        "eligible_count": sum(1 for c in candidates if c["eligible"]),
        "candidates": candidates,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_shift_swap",
        "description": "Validate a proposed on-call shift swap for overlaps, rest gaps, fatigue caps, and timezone fit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "shift_id": {"type": "string"},
                "new_owner": {"type": "string"},
                "min_rest_hours": {"type": "number", "default": 8.0},
                "max_consecutive_hours": {"type": "number", "default": 48.0},
                "owner_offsets": {"type": "object"},
            },
            "required": ["shifts", "shift_id", "new_owner"],
        },
    },
    {
        "name": "audit_schedule_coverage",
        "description": "Scan a shift layer for uncovered coverage gaps, overlapping assignments, and hours per owner.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "layer": {"type": "string", "default": "primary"},
            },
            "required": ["shifts"],
        },
    },
    {
        "name": "suggest_swap_candidates",
        "description": "Rank eligible teammates who can accept a shift swap safely with lowest load.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "shift_id": {"type": "string"},
                "pool": {"type": "array", "items": {"type": "string"}},
                "min_rest_hours": {"type": "number", "default": 8.0},
                "max_consecutive_hours": {"type": "number", "default": 48.0},
                "owner_offsets": {"type": "object"},
            },
            "required": ["shifts", "shift_id", "pool"],
        },
    },
    {
        "name": "check_timezone_ergonomics",
        "description": "Measure how well a UTC shift window overlaps an engineer's local waking hours.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "end": {"type": "string"},
                "utc_offset_hours": {"type": "number", "default": 0.0},
                "wake_start_hour": {"type": "integer", "default": 8},
                "wake_end_hour": {"type": "integer", "default": 22},
            },
            "required": ["start", "end"],
        },
    },
]

TOOL_HANDLERS = {
    "validate_shift_swap": validate_shift_swap,
    "audit_schedule_coverage": audit_schedule_coverage,
    "suggest_swap_candidates": suggest_swap_candidates,
    "check_timezone_ergonomics": check_timezone_ergonomics,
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
    parser = argparse.ArgumentParser(description="On-Call Shift Swap & Coverage Validator CLI")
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
