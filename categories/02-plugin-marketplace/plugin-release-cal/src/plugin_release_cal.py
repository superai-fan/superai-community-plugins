"""Plugin release-cadence and freeze-window calendar planner.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-release-cal"

_PRIORITY_RANK = {"critical": 4, "high": 3, "major": 3, "medium": 2, "minor": 2, "low": 1, "patch": 1}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "schedule_release_trains",
        "description": "Schedule candidate plugin releases into recurring batch train slots skipping blackouts.",
        "inputSchema": {
            "type": "object",
            "required": ["candidates", "start_date", "end_date"],
            "properties": {
                "candidates": {"type": "array"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "cadence_days": {"type": "integer"},
                "max_per_train": {"type": "integer"},
                "blackouts": {"type": "array"},
                "skip_weekends": {"type": "boolean"},
            },
        },
    },
    {
        "name": "detect_freeze_conflicts",
        "description": "Detect proposed releases conflicting with freeze windows, weekends, or lead times.",
        "inputSchema": {
            "type": "object",
            "required": ["proposals", "blackouts"],
            "properties": {
                "proposals": {"type": "array"},
                "blackouts": {"type": "array"},
                "skip_weekends": {"type": "boolean"},
                "as_of_date": {"type": "string"},
                "min_lead_days": {"type": "integer"},
            },
        },
    },
    {
        "name": "compute_semver_velocity",
        "description": "Compute SemVer bump distribution, cadence intervals, and stability ratio from release history.",
        "inputSchema": {
            "type": "object",
            "required": ["history"],
            "properties": {
                "history": {"type": "array"},
            },
        },
    },
    {
        "name": "balance_maintenance_backlog",
        "description": "Pack maintenance backlog items across release train slots by priority and age.",
        "inputSchema": {
            "type": "object",
            "required": ["backlog", "trains"],
            "properties": {
                "backlog": {"type": "array"},
                "trains": {"type": "array"},
                "default_capacity": {"type": "integer"},
            },
        },
    },
    {
        "name": "render_release_calendar",
        "description": "Render a Markdown release calendar report covering trains, conflicts, and backlog.",
        "inputSchema": {
            "type": "object",
            "required": ["candidates", "start_date", "end_date"],
            "properties": {
                "candidates": {"type": "array"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "cadence_days": {"type": "integer"},
                "max_per_train": {"type": "integer"},
                "blackouts": {"type": "array"},
                "backlog": {"type": "array"},
                "title": {"type": "string"},
            },
        },
    },
]


def _parse_date(raw: Any, field: str) -> date:
    if raw is None or not str(raw).strip():
        raise ValueError(f"Missing required ISO date field: {field}")
    try:
        return date.fromisoformat(str(raw).strip())
    except ValueError:
        raise ValueError(f"Invalid ISO date for {field}: {raw!r}")


def _parse_blackouts(raw_list: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    windows: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_list or []):
        if not isinstance(item, dict):
            raise ValueError(f"Blackout entry #{idx} must be an object.")
        start = _parse_date(item.get("start"), f"blackouts[{idx}].start")
        end = _parse_date(item.get("end"), f"blackouts[{idx}].end")
        if end < start:
            raise ValueError(f"Blackout window {item.get('name', idx)!r} has end before start.")
        windows.append(
            {
                "name": str(item.get("name") or f"freeze-{idx + 1}").strip(),
                "start": start,
                "end": end,
                "allow_hotfix": bool(item.get("allow_hotfix", False)),
            }
        )
    windows.sort(key=lambda w: (w["start"], w["end"]))
    return windows


def _parse_semver(raw: str) -> tuple[int, int, int] | None:
    text = str(raw).strip().lstrip("vV").split("-", 1)[0].split("+", 1)[0]
    parts = text.split(".")
    if len(parts) < 2 or len(parts) > 3:
        return None
    if not all(part.isdigit() for part in parts):
        return None
    nums = [int(part) for part in parts]
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2])


def _classify_bump(prev: tuple[int, int, int], curr: tuple[int, int, int]) -> str:
    if curr[0] > prev[0]:
        return "major"
    if curr[1] > prev[1]:
        return "minor"
    if curr[2] > prev[2]:
        return "patch"
    return "prerelease_or_same"


def _matching_blackout(target: date, windows: list[dict[str, Any]]) -> dict[str, Any] | None:
    for win in windows:
        if win["start"] <= target <= win["end"]:
            return win
    return None


def _generate_train_dates(
    start: date,
    end: date,
    cadence_days: int,
    windows: list[dict[str, Any]],
    skip_weekends: bool,
) -> tuple[list[date], list[dict[str, Any]]]:
    slots: list[date] = []
    skipped: list[dict[str, Any]] = []
    cursor = start
    while cursor <= end:
        candidate = cursor
        win = _matching_blackout(candidate, windows)
        if win is not None:
            skipped.append({"date": candidate.isoformat(), "reason": "blackout", "window": win["name"]})
        elif skip_weekends and candidate.weekday() >= 5:
            shift = 7 - candidate.weekday()
            shifted = candidate + timedelta(days=shift)
            if shifted <= end and _matching_blackout(shifted, windows) is None:
                slots.append(shifted)
            else:
                skipped.append({"date": candidate.isoformat(), "reason": "weekend"})
        else:
            slots.append(candidate)
        cursor += timedelta(days=cadence_days)
    unique_slots = sorted(set(slots))
    return unique_slots, skipped


def _tool_schedule_release_trains(args: dict[str, Any]) -> dict[str, Any]:
    start = _parse_date(args.get("start_date"), "start_date")
    end = _parse_date(args.get("end_date"), "end_date")
    if end < start:
        raise ValueError("end_date must be on or after start_date.")
    cadence_days = int(args.get("cadence_days", 7))
    max_per_train = int(args.get("max_per_train", 3))
    if cadence_days < 1:
        raise ValueError("cadence_days must be >= 1.")
    if max_per_train < 1:
        raise ValueError("max_per_train must be >= 1.")
    skip_weekends = bool(args.get("skip_weekends", True))
    windows = _parse_blackouts(args.get("blackouts"))
    slot_dates, skipped = _generate_train_dates(start, end, cadence_days, windows, skip_weekends)

    candidates = list(args.get("candidates") or [])
    normalized: list[dict[str, Any]] = []
    for item in candidates:
        if not isinstance(item, dict):
            raise ValueError("Each candidate must be an object.")
        pid = str(item.get("plugin_id") or item.get("id") or "").strip()
        if not pid:
            raise ValueError("Each candidate requires 'plugin_id'.")
        priority = str(item.get("priority", "medium")).strip().lower()
        bump = str(item.get("bump", "minor")).strip().lower()
        earliest = _parse_date(item["earliest_date"], "earliest_date") if item.get("earliest_date") else start
        normalized.append(
            {
                "plugin_id": pid,
                "version": str(item.get("version", "")).strip() or None,
                "priority": priority,
                "priority_rank": _PRIORITY_RANK.get(priority, 2),
                "bump": bump,
                "earliest": earliest,
            }
        )
    normalized.sort(key=lambda c: (-c["priority_rank"], c["earliest"], c["plugin_id"]))

    trains: list[dict[str, Any]] = [
        {"train_id": f"train-{i + 1:02d}", "date": d.isoformat(), "capacity": max_per_train, "releases": []}
        for i, d in enumerate(slot_dates)
    ]
    unscheduled: list[dict[str, Any]] = []
    for cand in normalized:
        placed = False
        for train in trains:
            train_date = date.fromisoformat(train["date"])
            if train_date >= cand["earliest"] and len(train["releases"]) < max_per_train:
                train["releases"].append(
                    {
                        "plugin_id": cand["plugin_id"],
                        "version": cand["version"],
                        "priority": cand["priority"],
                        "bump": cand["bump"],
                    }
                )
                placed = True
                break
        if not placed:
            unscheduled.append(
                {
                    "plugin_id": cand["plugin_id"],
                    "earliest_date": cand["earliest"].isoformat(),
                    "priority": cand["priority"],
                    "reason": "no_available_slot",
                }
            )

    scheduled_count = sum(len(t["releases"]) for t in trains)
    return {
        "trains": trains,
        "skipped_dates": skipped,
        "unscheduled": unscheduled,
        "summary": {
            "train_count": len(trains),
            "scheduled_count": scheduled_count,
            "unscheduled_count": len(unscheduled),
            "skipped_date_count": len(skipped),
            "utilization_pct": round(100.0 * scheduled_count / max(1, len(trains) * max_per_train), 1),
        },
    }


def _tool_detect_freeze_conflicts(args: dict[str, Any]) -> dict[str, Any]:
    proposals = list(args.get("proposals") or [])
    windows = _parse_blackouts(args.get("blackouts"))
    skip_weekends = bool(args.get("skip_weekends", True))
    as_of = _parse_date(args["as_of_date"], "as_of_date") if args.get("as_of_date") else None
    min_lead_days = int(args.get("min_lead_days", 0))
    conflicts: list[dict[str, Any]] = []
    approved: list[dict[str, Any]] = []

    for prop in proposals:
        if not isinstance(prop, dict):
            raise ValueError("Each proposal must be an object.")
        pid = str(prop.get("plugin_id") or prop.get("id") or "").strip()
        if not pid:
            raise ValueError("Each proposal requires 'plugin_id'.")
        rel_date = _parse_date(prop.get("date"), f"proposal[{pid}].date")
        is_hotfix = bool(prop.get("hotfix", False))
        reasons: list[str] = []
        win = _matching_blackout(rel_date, windows)
        if win is not None and not (is_hotfix and win["allow_hotfix"]):
            reasons.append(f"freeze_window:{win['name']}")
        if skip_weekends and rel_date.weekday() >= 5:
            reasons.append("weekend_hold")
        if as_of is not None and min_lead_days > 0 and (rel_date - as_of).days < min_lead_days:
            reasons.append(f"lead_time_short:{(rel_date - as_of).days}d<{min_lead_days}d")

        entry = {"plugin_id": pid, "date": rel_date.isoformat(), "hotfix": is_hotfix}
        if reasons:
            entry["reasons"] = reasons
            conflicts.append(entry)
        else:
            approved.append(entry)

    return {
        "conflicts": conflicts,
        "approved": approved,
        "summary": {
            "total_proposals": len(proposals),
            "conflict_count": len(conflicts),
            "approved_count": len(approved),
        },
    }


def _tool_compute_semver_velocity(args: dict[str, Any]) -> dict[str, Any]:
    history = list(args.get("history") or [])
    grouped: dict[str, list[tuple[date, tuple[int, int, int], str]]] = {}
    for item in history:
        if not isinstance(item, dict):
            raise ValueError("Each history entry must be an object.")
        pid = str(item.get("plugin_id") or item.get("id") or "").strip()
        ver_raw = str(item.get("version", "")).strip()
        parsed = _parse_semver(ver_raw)
        if not pid or parsed is None:
            raise ValueError(f"Invalid history entry for plugin {pid!r} version {ver_raw!r}.")
        rel_date = _parse_date(item.get("date"), f"history[{pid}].date")
        grouped.setdefault(pid, []).append((rel_date, parsed, ver_raw))

    per_plugin: dict[str, Any] = {}
    totals = {"major": 0, "minor": 0, "patch": 0, "prerelease_or_same": 0}
    for pid, entries in sorted(grouped.items()):
        entries.sort(key=lambda row: (row[0], row[1]))
        counts = {"major": 0, "minor": 0, "patch": 0, "prerelease_or_same": 0}
        intervals: list[int] = []
        for idx in range(1, len(entries)):
            prev_date, prev_ver, _ = entries[idx - 1]
            curr_date, curr_ver, _ = entries[idx]
            bump = _classify_bump(prev_ver, curr_ver)
            counts[bump] += 1
            totals[bump] += 1
            intervals.append(max(0, (curr_date - prev_date).days))
        total_bumps = max(1, sum(counts.values()))
        stability_ratio = round((counts["patch"] + counts["minor"]) / total_bumps, 3) if intervals else 1.0
        per_plugin[pid] = {
            "release_count": len(entries),
            "latest_version": entries[-1][2],
            "bumps": counts,
            "mean_interval_days": round(statistics.mean(intervals), 1) if intervals else None,
            "median_interval_days": round(statistics.median(intervals), 1) if intervals else None,
            "stability_ratio": stability_ratio,
        }

    return {
        "plugins": per_plugin,
        "summary": {
            "plugin_count": len(per_plugin),
            "total_releases": len(history),
            "bump_totals": totals,
        },
    }


def _tool_balance_maintenance_backlog(args: dict[str, Any]) -> dict[str, Any]:
    backlog = list(args.get("backlog") or [])
    trains_raw = list(args.get("trains") or [])
    default_cap = int(args.get("default_capacity", 3))
    if default_cap < 1:
        raise ValueError("default_capacity must be >= 1.")

    slots: list[dict[str, Any]] = []
    for idx, tr in enumerate(trains_raw):
        if isinstance(tr, str):
            slots.append({"train_id": f"train-{idx + 1:02d}", "date": tr, "capacity": default_cap, "items": [], "used": 0})
        elif isinstance(tr, dict):
            cap = int(tr.get("capacity", default_cap))
            slots.append(
                {
                    "train_id": str(tr.get("train_id") or f"train-{idx + 1:02d}"),
                    "date": str(tr.get("date", "")),
                    "capacity": max(0, cap),
                    "items": [],
                    "used": 0,
                }
            )
        else:
            raise ValueError("Each train must be an object or ISO date string.")

    items: list[dict[str, Any]] = []
    for entry in backlog:
        if not isinstance(entry, dict):
            raise ValueError("Each backlog entry must be an object.")
        iid = str(entry.get("id") or entry.get("plugin_id") or "").strip()
        if not iid:
            raise ValueError("Each backlog item requires 'id' or 'plugin_id'.")
        sev = str(entry.get("severity", "medium")).strip().lower()
        age_days = int(entry.get("age_days", 0))
        effort = max(1, int(entry.get("effort", 1)))
        score = _PRIORITY_RANK.get(sev, 2) * 10 + min(age_days, 90) * 0.2
        items.append({"id": iid, "severity": sev, "age_days": age_days, "effort": effort, "score": round(score, 2)})

    items.sort(key=lambda it: (-it["score"], -it["age_days"], it["id"]))
    deferred: list[dict[str, Any]] = []
    for item in items:
        fitting = [slot for slot in slots if slot["used"] + item["effort"] <= slot["capacity"]]
        if not fitting:
            deferred.append(item)
            continue
        # Pick slot with lowest current load to balance across trains
        target = min(fitting, key=lambda s: (s["used"] / max(1, s["capacity"]), s["date"]))
        target["items"].append(item)
        target["used"] += item["effort"]

    return {
        "allocations": slots,
        "deferred": deferred,
        "summary": {
            "total_items": len(items),
            "allocated_items": len(items) - len(deferred),
            "deferred_items": len(deferred),
            "remaining_capacity": sum(s["capacity"] - s["used"] for s in slots),
        },
    }


def _tool_render_release_calendar(args: dict[str, Any]) -> dict[str, Any]:
    plan = _tool_schedule_release_trains(args)
    title = str(args.get("title") or "Plugin Release Train Calendar").strip()
    lines = [
        f"# {title}",
        "",
        f"- Window: `{args.get('start_date')}` to `{args.get('end_date')}`",
        f"- Trains: **{plan['summary']['train_count']}** | Scheduled: **{plan['summary']['scheduled_count']}** | Utilization: **{plan['summary']['utilization_pct']}%**",
        "",
        "## Scheduled Trains",
        "",
    ]
    for train in plan["trains"]:
        names = ", ".join(f"`{r['plugin_id']}`" for r in train["releases"]) or "_open_"
        lines.append(f"- **{train['train_id']}** (`{train['date']}`, cap {train['capacity']}): {names}")
    if plan["skipped_dates"]:
        lines.extend(["", "## Skipped Freeze / Weekend Dates", ""])
        for sk in plan["skipped_dates"]:
            detail = f" ({sk['window']})" if sk.get("window") else ""
            lines.append(f"- `{sk['date']}`: {sk['reason']}{detail}")
    backlog_summary = None
    if args.get("backlog"):
        balanced = _tool_balance_maintenance_backlog({"backlog": args["backlog"], "trains": plan["trains"]})
        backlog_summary = balanced["summary"]
        lines.extend(
            [
                "",
                "## Backlog Allocation Summary",
                "",
                f"- Allocated: **{backlog_summary['allocated_items']}** | Deferred: **{backlog_summary['deferred_items']}**",
            ]
        )
    return {"markdown": "\n".join(lines) + "\n", "summary": plan["summary"], "backlog_summary": backlog_summary}


_DISPATCH = {
    "schedule_release_trains": _tool_schedule_release_trains,
    "detect_freeze_conflicts": _tool_detect_freeze_conflicts,
    "compute_semver_velocity": _tool_compute_semver_velocity,
    "balance_maintenance_backlog": _tool_balance_maintenance_backlog,
    "render_release_calendar": _tool_render_release_calendar,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-release-cal")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
