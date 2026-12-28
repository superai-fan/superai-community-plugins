"""Pure-stdlib rotation, on-call, and reviewer assignment fairness auditor."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from typing import Any

PLUGIN_ID = "superai-roster-fairness-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_gini_fairness",
        "description": "Compute Gini coefficient, Jain fairness index, and load spread across assignees.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assignments": {"type": "array", "items": {"type": "object"}},
                "members": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["assignments"],
        },
    },
    {
        "name": "audit_roster_equity",
        "description": "Audit Gini fairness, weekend/holiday equity, streaks, and idle members.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assignments": {"type": "array", "items": {"type": "object"}},
                "members": {"type": "array", "items": {"type": "string"}},
                "holidays": {"type": "array", "items": {"type": "string"}},
                "max_streak_days": {"type": "integer"},
            },
            "required": ["assignments"],
        },
    },
    {
        "name": "detect_consecutive_streaks",
        "description": "Detect members assigned beyond max_streak_days consecutively.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assignments": {"type": "array", "items": {"type": "object"}},
                "max_streak_days": {"type": "integer"},
            },
            "required": ["assignments"],
        },
    },
    {
        "name": "suggest_minimal_swaps",
        "description": "Suggest minimal reassignments to lower assignment Gini coefficient.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assignments": {"type": "array", "items": {"type": "object"}},
                "members": {"type": "array", "items": {"type": "string"}},
                "max_swaps": {"type": "integer"},
            },
            "required": ["assignments"],
        },
    },
    {
        "name": "render_fairness_markdown",
        "description": "Render a clean Markdown fairness audit report table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "assignments": {"type": "array", "items": {"type": "object"}},
                "members": {"type": "array", "items": {"type": "string"}},
                "holidays": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
            },
            "required": ["assignments"],
        },
    },
]


def _gini(values: list[float]) -> float:
    n = len(values)
    total = sum(values)
    if n == 0 or total == 0:
        return 0.0
    ordered = sorted(values)
    weighted = sum((i + 1) * v for i, v in enumerate(ordered))
    return round(max(0.0, (2.0 * weighted) / (n * total) - (n + 1.0) / n), 4)


def _jain(values: list[float]) -> float:
    if not values:
        return 1.0
    sq_sum = sum(v * v for v in values)
    if sq_sum == 0:
        return 1.0
    s = sum(values)
    return round((s * s) / (len(values) * sq_sum), 4)


def _norm_assignments(assignments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(assignments, list):
        raise ValueError("assignments must be a list of objects")
    out: list[dict[str, Any]] = []
    for idx, row in enumerate(assignments):
        if not isinstance(row, dict):
            raise ValueError(f"Assignment at index {idx} must be an object")
        who = str(row.get("assignee", row.get("responder", ""))).strip()
        if not who:
            raise ValueError(f"Assignment at index {idx} requires non-empty 'assignee'")
        d_raw = row.get("date")
        d_obj = date.fromisoformat(str(d_raw).strip()[:10]) if d_raw else None
        weight = float(row.get("weight", 1.0))
        if weight <= 0:
            raise ValueError(f"Assignment weight must be positive at index {idx}")
        out.append({
            "id": str(row.get("id", f"slot-{idx + 1}")),
            "assignee": who,
            "date": d_obj,
            "date_str": d_obj.isoformat() if d_obj else None,
            "weight": weight,
        })
    return out


def compute_gini_fairness(assignments: list[dict[str, Any]], members: list[str] | None = None) -> dict[str, Any]:
    """Compute Gini coefficient, Jain index, and per-member counts/loads."""
    rows = _norm_assignments(assignments)
    roster = sorted({str(m).strip() for m in (members or []) if str(m).strip()} | {r["assignee"] for r in rows})
    loads = {m: 0.0 for m in roster}
    counts = {m: 0 for m in roster}
    for r in rows:
        loads[r["assignee"]] = loads.get(r["assignee"], 0.0) + r["weight"]
        counts[r["assignee"]] = counts.get(r["assignee"], 0) + 1

    vals = [loads[m] for m in roster]
    g = _gini(vals)
    j = _jain(vals)
    return {
        "member_count": len(roster),
        "assignment_count": len(rows),
        "gini": g,
        "jain_index": j,
        "min_load": round(min(vals), 2) if vals else 0.0,
        "max_load": round(max(vals), 2) if vals else 0.0,
        "spread": round((max(vals) - min(vals)), 2) if vals else 0.0,
        "mean_load": round(sum(vals) / len(vals), 2) if vals else 0.0,
        "counts": counts,
        "loads": {k: round(v, 2) for k, v in loads.items()},
    }


def detect_consecutive_streaks(assignments: list[dict[str, Any]], max_streak_days: int = 3) -> dict[str, Any]:
    """Detect members assigned consecutively beyond max_streak_days."""
    if int(max_streak_days) < 1:
        raise ValueError("max_streak_days must be >= 1")
    rows = _norm_assignments(assignments)
    by_member: dict[str, set[date]] = {}
    for r in rows:
        if r["date"] is not None:
            by_member.setdefault(r["assignee"], set()).add(r["date"])

    alerts: list[dict[str, Any]] = []
    for member, days in sorted(by_member.items()):
        ordered = sorted(days)
        if not ordered:
            continue
        start = prev = ordered[0]
        length = 1
        for cur in ordered[1:]:
            if (cur - prev).days == 1:
                length += 1
                prev = cur
            else:
                if length > int(max_streak_days):
                    alerts.append({"assignee": member, "start": start.isoformat(), "end": prev.isoformat(), "days": length})
                start = prev = cur
                length = 1
        if length > int(max_streak_days):
            alerts.append({"assignee": member, "start": start.isoformat(), "end": prev.isoformat(), "days": length})

    return {"max_streak_days": int(max_streak_days), "alert_count": len(alerts), "streaks": alerts}


def audit_roster_equity(
    assignments: list[dict[str, Any]],
    members: list[str] | None = None,
    holidays: list[str] | None = None,
    max_streak_days: int = 3,
) -> dict[str, Any]:
    """Run comprehensive equity audit including Gini, weekends, holidays, and streaks."""
    rows = _norm_assignments(assignments)
    fair = compute_gini_fairness(assignments, members=members)
    streaks = detect_consecutive_streaks(assignments, max_streak_days=max_streak_days)
    hol_set = {str(h).strip()[:10] for h in (holidays or []) if str(h).strip()}

    weekend_counts = {m: 0 for m in fair["counts"]}
    holiday_counts = {m: 0 for m in fair["counts"]}
    for r in rows:
        if r["date"] is not None and r["date"].weekday() >= 5:
            weekend_counts[r["assignee"]] += 1
        if r["date_str"] and r["date_str"] in hol_set:
            holiday_counts[r["assignee"]] += 1

    weekend_gini = _gini([float(v) for v in weekend_counts.values()])
    holiday_gini = _gini([float(v) for v in holiday_counts.values()])
    idle_members = sorted(m for m, c in fair["counts"].items() if c == 0)

    g = fair["gini"]
    if g <= 0.10 and not streaks["alert_count"] and not idle_members:
        grade = "A"
    elif g <= 0.20 and streaks["alert_count"] <= 1:
        grade = "B"
    elif g <= 0.30:
        grade = "C"
    elif g <= 0.45:
        grade = "D"
    else:
        grade = "F"

    return {
        "grade": grade,
        "gini": g,
        "jain_index": fair["jain_index"],
        "weekend_gini": weekend_gini,
        "holiday_gini": holiday_gini,
        "idle_members": idle_members,
        "weekend_counts": weekend_counts,
        "holiday_counts": holiday_counts,
        "streak_alerts": streaks["streaks"],
        "loads": fair["loads"],
        "counts": fair["counts"],
    }


def suggest_minimal_swaps(
    assignments: list[dict[str, Any]],
    members: list[str] | None = None,
    max_swaps: int = 5,
) -> dict[str, Any]:
    """Greedily propose minimal reassignments from heaviest to lightest members."""
    if int(max_swaps) < 1:
        raise ValueError("max_swaps must be >= 1")
    rows = _norm_assignments(assignments)
    roster = sorted({str(m).strip() for m in (members or []) if str(m).strip()} | {r["assignee"] for r in rows})
    if len(roster) < 2 or not rows:
        return {"before_gini": 0.0, "after_gini": 0.0, "swap_count": 0, "swaps": []}

    loads = {m: 0.0 for m in roster}
    for r in rows:
        loads[r["assignee"]] += r["weight"]

    before_gini = _gini([loads[m] for m in roster])
    cur_gini = before_gini
    swaps: list[dict[str, Any]] = []
    trial = [dict(r) for r in rows]

    for _ in range(int(max_swaps)):
        heaviest = max(roster, key=lambda m: (loads[m], m))
        lightest = min(roster, key=lambda m: (loads[m], m))
        if heaviest == lightest or loads[heaviest] <= loads[lightest]:
            break
        slot = next((r for r in trial if r["assignee"] == heaviest), None)
        if slot is None:
            break
        w = slot["weight"]
        cand_loads = dict(loads)
        cand_loads[heaviest] -= w
        cand_loads[lightest] += w
        next_gini = _gini([cand_loads[m] for m in roster])
        if next_gini >= cur_gini:
            break
        slot["assignee"] = lightest
        loads = cand_loads
        cur_gini = next_gini
        swaps.append({
            "slot_id": slot["id"],
            "date": slot["date_str"],
            "from_assignee": heaviest,
            "to_assignee": lightest,
            "weight": w,
            "gini_after": cur_gini,
        })

    return {
        "before_gini": before_gini,
        "after_gini": cur_gini,
        "gini_delta": round(before_gini - cur_gini, 4),
        "swap_count": len(swaps),
        "swaps": swaps,
    }


def render_fairness_markdown(
    assignments: list[dict[str, Any]],
    members: list[str] | None = None,
    holidays: list[str] | None = None,
    title: str = "Roster Fairness Report",
) -> dict[str, Any]:
    """Render a clean Markdown fairness audit summary table."""
    audit = audit_roster_equity(assignments, members=members, holidays=holidays)
    swaps = suggest_minimal_swaps(assignments, members=members)
    lines = [
        f"# {title}",
        "",
        f"- Grade: **{audit['grade']}** | Gini: `{audit['gini']}` | Jain: `{audit['jain_index']}` | Weekend Gini: `{audit['weekend_gini']}`",
        "",
        "| Member | Assignments | Load | Weekend | Holiday |",
        "| --- | --- | --- | --- | --- |",
    ]
    for m in sorted(audit["counts"]):
        lines.append(
            f"| {m} | {audit['counts'][m]} | {audit['loads'][m]} | "
            f"{audit['weekend_counts'][m]} | {audit['holiday_counts'][m]} |"
        )
    if swaps["swaps"]:
        lines.extend(["", "## Suggested Swaps", ""])
        for s in swaps["swaps"]:
            lines.append(f"- Move `{s['slot_id']}` ({s['date'] or 'unscheduled'}): `{s['from_assignee']}` -> `{s['to_assignee']}` (Gini -> `{s['gini_after']}`)")
    return {"format": "markdown", "grade": audit["grade"], "gini": audit["gini"], "content": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_gini_fairness":
            res = compute_gini_fairness(args["assignments"], args.get("members"))
        elif tool_name == "audit_roster_equity":
            res = audit_roster_equity(
                args["assignments"],
                args.get("members"),
                args.get("holidays"),
                int(args.get("max_streak_days", 3)),
            )
        elif tool_name == "detect_consecutive_streaks":
            res = detect_consecutive_streaks(args["assignments"], int(args.get("max_streak_days", 3)))
        elif tool_name == "suggest_minimal_swaps":
            res = suggest_minimal_swaps(args["assignments"], args.get("members"), int(args.get("max_swaps", 5)))
        elif tool_name == "render_fairness_markdown":
            res = render_fairness_markdown(
                args["assignments"],
                args.get("members"),
                args.get("holidays"),
                str(args.get("title", "Roster Fairness Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Roster fairness auditor")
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
