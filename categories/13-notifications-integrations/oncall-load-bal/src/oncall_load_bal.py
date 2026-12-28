"""Multi-Team On-Call Equity & Holiday Audit (superai-oncall-load-bal).

Pure Python 3.12 standard-library module computing weighted on-call burden
across teams, Gini imbalance, burnout flags, swap compensation ledgers, and
holiday assignment recommendations.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-oncall-load-bal"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_team_equity",
        "description": "Compute weighted on-call burden (hours, nights, weekends, holidays), Gini imbalance, and burnout flags per team.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "burnout_point_threshold": {"type": "number", "exclusiveMinimum": 0, "default": 180.0},
            },
            "required": ["shifts"],
        },
    },
    {
        "name": "reconcile_swap_ledger",
        "description": "Compute net swap credit/debt balances between responders from shift swap records.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "swaps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["swaps"],
        },
    },
    {
        "name": "suggest_holiday_assignments",
        "description": "Rank eligible responders for upcoming holiday shifts prioritizing lowest historical burden and zero recent holidays.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "candidates": {"type": "array", "items": {"type": "string"}},
                "holidays_needed": {"type": "integer", "minimum": 1, "default": 1},
            },
            "required": ["shifts", "candidates"],
        },
    },
    {
        "name": "render_equity_report",
        "description": "Render a Markdown audit report covering cross-team equity, Gini imbalance, and swap balances.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shifts": {"type": "array", "items": {"type": "object"}},
                "swaps": {"type": "array", "items": {"type": "object"}, "default": []},
                "burnout_point_threshold": {"type": "number", "exclusiveMinimum": 0, "default": 180.0},
            },
            "required": ["shifts"],
        },
    },
]


def _gini(values: list[float]) -> float:
    if len(values) <= 1 or sum(values) == 0:
        return 0.0
    ordered = sorted(values)
    n = len(ordered)
    weighted = sum((idx + 1) * val for idx, val in enumerate(ordered))
    return round((2.0 * weighted) / (n * sum(ordered)) - (n + 1.0) / n, 3)


def _shift_points(shift: dict[str, Any]) -> float:
    hours = float(shift.get("hours", 8.0))
    night_hours = float(shift.get("night_hours", 0.0))
    if hours < 0 or night_hours < 0:
        raise ValueError("hours and night_hours cannot be negative")
    pts = hours * 1.0 + night_hours * 0.5
    if bool(shift.get("is_weekend", False)):
        pts += hours * 0.5
    if bool(shift.get("is_holiday", False)):
        pts += hours * 1.0
    return round(pts, 2)


def audit_team_equity(
    shifts: list[dict[str, Any]],
    burnout_point_threshold: float = 180.0,
) -> dict[str, Any]:
    """Audit weighted on-call burden and fairness per team."""
    if not isinstance(shifts, list):
        raise ValueError("shifts must be a list")
    thresh = float(burnout_point_threshold)
    if thresh <= 0:
        raise ValueError("burnout_point_threshold must be positive")

    teams: dict[str, dict[str, dict[str, float]]] = {}
    for idx, raw in enumerate(shifts):
        if not isinstance(raw, dict):
            raise ValueError(f"shifts[{idx}] must be an object")
        team = str(raw.get("team", "default")).strip() or "default"
        resp = str(raw.get("responder", "")).strip()
        if not resp:
            raise ValueError(f"shifts[{idx}].responder must be non-empty")
        pts = _shift_points(raw)
        hrs = float(raw.get("hours", 8.0))
        bucket = teams.setdefault(team, {}).setdefault(
            resp,
            {"hours": 0.0, "night_hours": 0.0, "weekend_shifts": 0.0, "holiday_shifts": 0.0, "points": 0.0},
        )
        bucket["hours"] += hrs
        bucket["night_hours"] += float(raw.get("night_hours", 0.0))
        bucket["weekend_shifts"] += 1.0 if bool(raw.get("is_weekend", False)) else 0.0
        bucket["holiday_shifts"] += 1.0 if bool(raw.get("is_holiday", False)) else 0.0
        bucket["points"] += pts

    team_reports: list[dict[str, Any]] = []
    burnout_flagged: list[str] = []

    for team_name, members in sorted(teams.items()):
        pts_list = [m["points"] for m in members.values()]
        gini = _gini(pts_list)
        tier = "balanced" if gini < 0.15 else ("moderate_skew" if gini < 0.3 else "imbalanced")
        member_rows = []
        for resp, stats in sorted(members.items(), key=lambda kv: (-kv[1]["points"], kv[0])):
            flagged = stats["points"] >= thresh
            if flagged:
                burnout_flagged.append(f"{team_name}:{resp}")
            member_rows.append(
                {
                    "responder": resp,
                    "hours": round(stats["hours"], 1),
                    "night_hours": round(stats["night_hours"], 1),
                    "weekend_shifts": int(stats["weekend_shifts"]),
                    "holiday_shifts": int(stats["holiday_shifts"]),
                    "burden_points": round(stats["points"], 2),
                    "burnout_flag": flagged,
                }
            )
        team_reports.append(
            {
                "team": team_name,
                "responder_count": len(member_rows),
                "total_points": round(sum(pts_list), 2),
                "gini": gini,
                "equity_tier": tier,
                "responders": member_rows,
            }
        )

    return {
        "team_count": len(team_reports),
        "burnout_threshold": thresh,
        "burnout_flagged": burnout_flagged,
        "teams": team_reports,
    }


def reconcile_swap_ledger(swaps: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute net swap credit/debt balances from shift swap records."""
    if not isinstance(swaps, list):
        raise ValueError("swaps must be a list")

    balances: dict[str, float] = {}
    for idx, raw in enumerate(swaps):
        if not isinstance(raw, dict):
            raise ValueError(f"swaps[{idx}] must be an object")
        from_user = str(raw.get("from_responder", "")).strip()
        to_user = str(raw.get("to_responder", "")).strip()
        if not from_user or not to_user:
            raise ValueError(f"swaps[{idx}] must define from_responder and to_responder")
        pts = float(raw.get("points", raw.get("hours", 8.0)))
        if pts <= 0:
            raise ValueError(f"swaps[{idx}] points must be positive")
        balances[from_user] = round(balances.get(from_user, 0.0) - pts, 2)
        balances[to_user] = round(balances.get(to_user, 0.0) + pts, 2)

    owed_to = sorted(
        [{"responder": k, "credit_points": v} for k, v in balances.items() if v > 0],
        key=lambda r: -r["credit_points"],
    )
    owes = sorted(
        [{"responder": k, "debt_points": abs(v)} for k, v in balances.items() if v < 0],
        key=lambda r: -r["debt_points"],
    )
    return {
        "swap_count": len(swaps),
        "balanced": len(owed_to) == 0 and len(owes) == 0,
        "net_balances": dict(sorted(balances.items())),
        "owed_compensation": owed_to,
        "owes_coverage": owes,
    }


def suggest_holiday_assignments(
    shifts: list[dict[str, Any]],
    candidates: list[str],
    holidays_needed: int = 1,
) -> dict[str, Any]:
    """Rank candidates for upcoming holiday shifts by lowest historical burden."""
    clean_cands = [str(c).strip() for c in (candidates or []) if str(c).strip()]
    if not clean_cands:
        raise ValueError("candidates must be a non-empty list")
    need = int(holidays_needed)
    if need < 1:
        raise ValueError("holidays_needed must be >= 1")

    hol_count: dict[str, int] = {c: 0 for c in clean_cands}
    pts_map: dict[str, float] = {c: 0.0 for c in clean_cands}
    for raw in shifts:
        resp = str(raw.get("responder", "")).strip()
        if resp in hol_count:
            pts_map[resp] += _shift_points(raw)
            if bool(raw.get("is_holiday", False)):
                hol_count[resp] += 1

    ranked = sorted(clean_cands, key=lambda c: (hol_count[c], pts_map[c], c))
    return {
        "holidays_needed": need,
        "recommended": ranked[:need],
        "rankings": [
            {"responder": c, "prior_holidays": hol_count[c], "burden_points": round(pts_map[c], 2)}
            for c in ranked
        ],
    }


def render_equity_report(
    shifts: list[dict[str, Any]],
    swaps: list[dict[str, Any]] | None = None,
    burnout_point_threshold: float = 180.0,
) -> dict[str, Any]:
    """Render a Markdown audit report for multi-team equity and swap balances."""
    equity = audit_team_equity(shifts, burnout_point_threshold=burnout_point_threshold)
    ledger = reconcile_swap_ledger(swaps or [])

    lines = [
        "# Multi-Team On-Call Equity Report",
        "",
        f"- **Teams Audited**: {equity['team_count']} | **Burnout Threshold**: {equity['burnout_threshold']} pts",
        f"- **Burnout Flags**: {', '.join(equity['burnout_flagged']) or 'none'}",
        "",
    ]
    for team in equity["teams"]:
        lines.append(f"## Team: {team['team']} (Gini={team['gini']}, {team['equity_tier']})")
        lines.append("| Responder | Hours | Night | Wknd | Holiday | Points | Flag |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for r in team["responders"]:
            lines.append(
                f"| {r['responder']} | {r['hours']} | {r['night_hours']} | {r['weekend_shifts']} | "
                f"{r['holiday_shifts']} | {r['burden_points']} | {'BURN' if r['burnout_flag'] else 'OK'} |"
            )
        lines.append("")

    if ledger["net_balances"]:
        lines.append("## Swap Compensation Balances")
        for user, bal in ledger["net_balances"].items():
            lines.append(f"- **{user}**: {bal:+.1f} pts")

    return {
        "team_count": equity["team_count"],
        "burnout_flag_count": len(equity["burnout_flagged"]),
        "markdown": "\n".join(lines),
    }


TOOL_HANDLERS = {
    "audit_team_equity": audit_team_equity,
    "reconcile_swap_ledger": reconcile_swap_ledger,
    "suggest_holiday_assignments": suggest_holiday_assignments,
    "render_equity_report": render_equity_report,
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
    parser = argparse.ArgumentParser(description="Multi-Team On-Call Equity & Holiday Audit CLI")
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
