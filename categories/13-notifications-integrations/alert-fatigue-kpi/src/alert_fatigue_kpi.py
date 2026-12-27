"""On-Call Alert Noise & Actionability KPI (superai-alert-fatigue-kpi).

Pure Python 3.12 standard-library module computing alert noise, actionability,
auto-resolve, and ACK ratios, off-hours concentration, service Gini inequality,
and progressive weekly improvement targets.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-alert-fatigue-kpi"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_fatigue_kpis",
        "description": "Compute auto-resolve, acknowledgement, actionability, noise, and off-hours alert ratios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "business_hours": {"type": "array", "items": {"type": "integer"}, "default": [9, 18]},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "rank_noisy_services",
        "description": "Rank services by alert volume and noise rate while computing the alert Gini inequality index.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "plan_weekly_targets",
        "description": "Generate progressive weekly noise-reduction and actionability improvement targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "weeks": {"type": "integer", "minimum": 1, "maximum": 12, "default": 4},
                "target_actionable_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 85.0},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "render_kpi_markdown",
        "description": "Render an executive Markdown KPI board summarizing alert health, noisy services, and targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "team": {"type": "string", "default": "Core SRE"},
                "alerts": {"type": "array", "items": {"type": "object"}},
                "weeks": {"type": "integer", "minimum": 1, "maximum": 12, "default": 4},
                "target_actionable_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 85.0},
            },
            "required": ["alerts"],
        },
    },
]


def _parse_iso_utc(raw: str, field_name: str = "timestamp") -> datetime:
    text = str(raw or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 {field_name}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _gini(values: list[float]) -> float:
    if len(values) <= 1 or sum(values) == 0:
        return 0.0
    ordered = sorted(values)
    n = len(ordered)
    weighted = sum((idx + 1) * val for idx, val in enumerate(ordered))
    return round((2.0 * weighted) / (n * sum(ordered)) - (n + 1.0) / n, 3)


def compute_fatigue_kpis(
    alerts: list[dict[str, Any]],
    business_hours: list[int] | None = None,
) -> dict[str, Any]:
    """Compute core on-call alert fatigue KPIs."""
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list")
    bh = business_hours if business_hours is not None else [9, 18]
    if len(bh) != 2 or not (0 <= int(bh[0]) <= 23 and 0 <= int(bh[1]) <= 23):
        raise ValueError("business_hours must be [start_hour, end_hour] in 0..23")
    bh_start, bh_end = int(bh[0]), int(bh[1])

    total = len(alerts)
    if total == 0:
        return {
            "total_alerts": 0,
            "actionable_pct": 100.0,
            "noise_pct": 0.0,
            "auto_resolve_pct": 0.0,
            "ack_pct": 0.0,
            "off_hours_pct": 0.0,
            "fatigue_grade": "A",
        }

    actionable = 0
    auto_resolved = 0
    acked = 0
    off_hours = 0

    for idx, raw in enumerate(alerts):
        if not isinstance(raw, dict):
            raise ValueError(f"alerts[{idx}] must be an object")
        dt = _parse_iso_utc(raw.get("timestamp", "2026-06-29T12:00:00Z"), f"alerts[{idx}].timestamp")
        if bool(raw.get("actionable", True)):
            actionable += 1
        if bool(raw.get("auto_resolved", False)):
            auto_resolved += 1
        if bool(raw.get("acked", True)):
            acked += 1
        is_weekend = dt.weekday() >= 5
        in_bh = (bh_start <= dt.hour < bh_end) and not is_weekend
        if not in_bh:
            off_hours += 1

    action_pct = round(actionable / total * 100.0, 2)
    noise_pct = round(100.0 - action_pct, 2)
    auto_pct = round(auto_resolved / total * 100.0, 2)
    ack_pct = round(acked / total * 100.0, 2)
    off_pct = round(off_hours / total * 100.0, 2)

    if action_pct >= 85 and auto_pct <= 15 and off_pct <= 35:
        grade = "A"
    elif action_pct >= 70 and auto_pct <= 30:
        grade = "B"
    elif action_pct >= 50:
        grade = "C"
    else:
        grade = "D"

    return {
        "total_alerts": total,
        "actionable_pct": action_pct,
        "noise_pct": noise_pct,
        "auto_resolve_pct": auto_pct,
        "ack_pct": ack_pct,
        "off_hours_pct": off_pct,
        "fatigue_grade": grade,
    }


def rank_noisy_services(alerts: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank services by noise rate and volume with Gini inequality index."""
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list")

    stats: dict[str, dict[str, int]] = {}
    for raw in alerts:
        svc = str(raw.get("service", "core")).strip() or "core"
        row = stats.setdefault(svc, {"total": 0, "noise": 0, "auto_resolved": 0})
        row["total"] += 1
        if not bool(raw.get("actionable", True)):
            row["noise"] += 1
        if bool(raw.get("auto_resolved", False)):
            row["auto_resolved"] += 1

    ranked: list[dict[str, Any]] = []
    for svc, row in stats.items():
        noise_pct = round(row["noise"] / max(1, row["total"]) * 100.0, 1)
        ranked.append(
            {
                "service": svc,
                "total_alerts": row["total"],
                "noise_alerts": row["noise"],
                "auto_resolved_alerts": row["auto_resolved"],
                "noise_pct": noise_pct,
            }
        )
    ranked.sort(key=lambda r: (-r["noise_alerts"], -r["total_alerts"], r["service"]))
    gini = _gini([float(r["total_alerts"]) for r in ranked])
    return {
        "service_count": len(ranked),
        "alert_gini": gini,
        "services": ranked,
    }


def plan_weekly_targets(
    alerts: list[dict[str, Any]],
    weeks: int = 4,
    target_actionable_pct: float = 85.0,
) -> dict[str, Any]:
    """Build progressive weekly improvement targets from current baseline."""
    wk_count = int(weeks)
    goal = float(target_actionable_pct)
    if wk_count < 1 or wk_count > 12:
        raise ValueError("weeks must be between 1 and 12")
    if goal < 0 or goal > 100:
        raise ValueError("target_actionable_pct must be in 0..100")

    base = compute_fatigue_kpis(alerts)
    cur_act = base["actionable_pct"]
    gap = max(0.0, goal - cur_act)
    milestones: list[dict[str, Any]] = []
    for w in range(1, wk_count + 1):
        step_act = round(min(goal, cur_act + gap * (w / wk_count)), 1)
        step_noise = round(100.0 - step_act, 1)
        milestones.append(
            {
                "week": w,
                "target_actionable_pct": step_act,
                "max_noise_pct": step_noise,
            }
        )

    return {
        "baseline_actionable_pct": cur_act,
        "goal_actionable_pct": goal,
        "gap_pct": round(gap, 1),
        "weeks": wk_count,
        "milestones": milestones,
    }


def render_kpi_markdown(
    alerts: list[dict[str, Any]],
    team: str = "Core SRE",
    weeks: int = 4,
    target_actionable_pct: float = 85.0,
) -> dict[str, Any]:
    """Render an executive Markdown KPI board."""
    kpis = compute_fatigue_kpis(alerts)
    svcs = rank_noisy_services(alerts)
    plan = plan_weekly_targets(alerts, weeks=weeks, target_actionable_pct=target_actionable_pct)

    lines = [
        f"# Alert Fatigue KPI Board — {team}",
        "",
        f"- **Grade**: `{kpis['fatigue_grade']}` | **Total Alerts**: {kpis['total_alerts']}",
        f"- **Actionable**: {kpis['actionable_pct']}% | **Noise**: {kpis['noise_pct']}%",
        f"- **Auto-Resolve**: {kpis['auto_resolve_pct']}% | **ACK Rate**: {kpis['ack_pct']}% | **Off-Hours**: {kpis['off_hours_pct']}%",
        f"- **Service Concentration (Gini)**: {svcs['alert_gini']}",
        "",
        "## Noisy Services",
        "| Service | Total | Noise | Auto-Resolved | Noise % |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in svcs["services"]:
        lines.append(f"| {row['service']} | {row['total_alerts']} | {row['noise_alerts']} | {row['auto_resolved_alerts']} | {row['noise_pct']}% |")

    lines.extend(["", "## Weekly Improvement Targets", "| Week | Target Actionable % | Max Noise % |", "| --- | --- | --- |"])
    for m in plan["milestones"]:
        lines.append(f"| W{m['week']} | {m['target_actionable_pct']}% | {m['max_noise_pct']}% |")

    return {
        "team": team,
        "fatigue_grade": kpis["fatigue_grade"],
        "markdown": "\n".join(lines),
    }


TOOL_HANDLERS = {
    "compute_fatigue_kpis": compute_fatigue_kpis,
    "rank_noisy_services": rank_noisy_services,
    "plan_weekly_targets": plan_weekly_targets,
    "render_kpi_markdown": render_kpi_markdown,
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
    parser = argparse.ArgumentParser(description="On-Call Alert Noise & Actionability KPI CLI")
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
