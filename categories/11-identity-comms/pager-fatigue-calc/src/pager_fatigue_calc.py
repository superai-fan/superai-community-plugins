"""Pure-stdlib alerting noise and on-call paging-fatigue analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-pager-fatigue-calc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_alert_noise",
        "description": "Compute duplicate-storm ratio, actionable %, off-hours interrupts, and fatigue score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "storm_window_seconds": {"type": "integer"},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "detect_flapping_rules",
        "description": "Detect alert rules oscillating rapidly between firing and resolved states.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "min_transitions": {"type": "integer"},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "rank_noisy_alerts",
        "description": "Rank highest-noise alert rules and emit tune/mute recommendations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "top_n": {"type": "integer"},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "simulate_tuning_impact",
        "description": "Simulate page-volume savings from muting rules and applying dedupe windows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "mute_rules": {"type": "array", "items": {"type": "string"}},
                "dedupe_window_seconds": {"type": "integer"},
            },
            "required": ["alerts"],
        },
    },
    {
        "name": "render_fatigue_markdown",
        "description": "Render a concise Markdown report of on-call fatigue and top noisy alerts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alerts": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
            },
            "required": ["alerts"],
        },
    },
]


def _parse_ts(val: Any) -> datetime | None:
    if val is None or str(val).strip() == "":
        return None
    dt = datetime.fromisoformat(str(val).strip().replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _is_off_hours(dt: datetime | None) -> bool:
    if dt is None:
        return False
    return dt.weekday() >= 5 or dt.hour < 9 or dt.hour >= 18


def _is_actionable(row: dict[str, Any]) -> bool:
    if "actionable" in row:
        return bool(row["actionable"])
    outcome = str(row.get("outcome", "")).strip().lower()
    if outcome in ("mitigated", "ticket_created", "escalated", "fixed"):
        return True
    return False


def analyze_alert_noise(alerts: list[dict[str, Any]], storm_window_seconds: int = 600) -> dict[str, Any]:
    """Compute duplicate-storm ratio, actionable rate, off-hours interrupts, and fatigue score."""
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list of alert objects")
    if int(storm_window_seconds) < 0:
        raise ValueError("storm_window_seconds cannot be negative")

    total = len(alerts)
    if total == 0:
        return {
            "total_pages": 0,
            "actionable_count": 0,
            "actionable_pct": 100.0,
            "duplicate_storm_count": 0,
            "duplicate_storm_pct": 0.0,
            "off_hours_count": 0,
            "off_hours_pct": 0.0,
            "fatigue_score": 0,
            "band": "healthy",
        }

    ordered = sorted(
        [a for a in alerts if isinstance(a, dict)],
        key=lambda a: (_parse_ts(a.get("timestamp")) is None, _parse_ts(a.get("timestamp")) or datetime.min.replace(tzinfo=timezone.utc)),
    )
    actionable = 0
    off_hours = 0
    duplicates = 0
    last_by_rule: dict[str, datetime] = {}

    for row in ordered:
        rule = str(row.get("rule", "unknown")).strip() or "unknown"
        dt = _parse_ts(row.get("timestamp"))
        if _is_actionable(row):
            actionable += 1
        if _is_off_hours(dt):
            off_hours += 1
        if dt is not None:
            prev = last_by_rule.get(rule)
            if prev is not None and (dt - prev).total_seconds() <= int(storm_window_seconds):
                duplicates += 1
            last_by_rule[rule] = dt

    act_pct = round((actionable / total) * 100.0, 2)
    dup_pct = round((duplicates / total) * 100.0, 2)
    off_pct = round((off_hours / total) * 100.0, 2)
    noise_pct = 100.0 - act_pct
    score = int(round(min(100.0, noise_pct * 0.45 + dup_pct * 0.30 + off_pct * 0.25)))
    band = "critical" if score >= 65 else ("elevated" if score >= 35 else "healthy")

    return {
        "total_pages": total,
        "actionable_count": actionable,
        "actionable_pct": act_pct,
        "duplicate_storm_count": duplicates,
        "duplicate_storm_pct": dup_pct,
        "off_hours_count": off_hours,
        "off_hours_pct": off_pct,
        "fatigue_score": score,
        "band": band,
    }


def detect_flapping_rules(alerts: list[dict[str, Any]], min_transitions: int = 4) -> dict[str, Any]:
    """Identify alert rules alternating rapidly between firing and resolved states."""
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list of alert objects")
    if int(min_transitions) < 2:
        raise ValueError("min_transitions must be >= 2")

    by_rule: dict[str, list[tuple[datetime | None, str]]] = {}
    for row in alerts:
        if not isinstance(row, dict):
            continue
        rule = str(row.get("rule", "unknown")).strip() or "unknown"
        state = str(row.get("state", "firing")).strip().lower()
        by_rule.setdefault(rule, []).append((_parse_ts(row.get("timestamp")), state))

    flapping: list[dict[str, Any]] = []
    for rule, seq in sorted(by_rule.items()):
        seq.sort(key=lambda x: (x[0] is None, x[0] or datetime.min.replace(tzinfo=timezone.utc)))
        transitions = 0
        prev_state: str | None = None
        for _, st in seq:
            if prev_state is not None and st != prev_state:
                transitions += 1
            prev_state = st
        if transitions >= int(min_transitions):
            flapping.append({
                "rule": rule,
                "events": len(seq),
                "transitions": transitions,
                "recommendation": "add_for_duration_or_hysteresis",
            })

    flapping.sort(key=lambda x: -x["transitions"])
    return {"min_transitions": int(min_transitions), "flapping_count": len(flapping), "flapping_rules": flapping}


def rank_noisy_alerts(alerts: list[dict[str, Any]], top_n: int = 10) -> dict[str, Any]:
    """Rank alert rules by noise score with tune/mute recommendations."""
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list of alert objects")
    if int(top_n) < 1:
        raise ValueError("top_n must be >= 1")

    buckets: dict[str, dict[str, Any]] = {}
    for row in alerts:
        if not isinstance(row, dict):
            continue
        rule = str(row.get("rule", "unknown")).strip() or "unknown"
        b = buckets.setdefault(rule, {"rule": rule, "total": 0, "actionable": 0, "off_hours": 0})
        b["total"] += 1
        if _is_actionable(row):
            b["actionable"] += 1
        if _is_off_hours(_parse_ts(row.get("timestamp"))):
            b["off_hours"] += 1

    ranked: list[dict[str, Any]] = []
    for b in buckets.values():
        tot = b["total"]
        act_pct = round((b["actionable"] / tot) * 100.0, 1)
        unact_frac = 1.0 - (b["actionable"] / tot)
        noise_score = round(tot * (0.3 + unact_frac * 0.7) + b["off_hours"] * 0.5, 2)
        if act_pct == 0.0 and tot >= 3:
            rec = "mute_or_delete"
        elif act_pct < 30.0:
            rec = "raise_threshold"
        elif b["off_hours"] > tot * 0.5 and act_pct < 70.0:
            rec = "downgrade_to_ticket"
        else:
            rec = "keep"
        ranked.append({
            "rule": b["rule"],
            "total_pages": tot,
            "actionable_pct": act_pct,
            "off_hours_pages": b["off_hours"],
            "noise_score": noise_score,
            "recommendation": rec,
        })

    ranked.sort(key=lambda x: (-x["noise_score"], -x["total_pages"], x["rule"]))
    return {"rule_count": len(ranked), "top_noisy": ranked[:int(top_n)]}


def simulate_tuning_impact(
    alerts: list[dict[str, Any]],
    mute_rules: list[str] | None = None,
    dedupe_window_seconds: int = 600,
) -> dict[str, Any]:
    """Quantify page-volume savings from muting rules and widening dedupe windows."""
    if not isinstance(alerts, list):
        raise ValueError("alerts must be a list of alert objects")
    muted = {str(r).strip() for r in (mute_rules or []) if str(r).strip()}
    remaining = [a for a in alerts if isinstance(a, dict) and str(a.get("rule", "")).strip() not in muted]
    muted_removed = len(alerts) - len(remaining)

    after_noise = analyze_alert_noise(remaining, storm_window_seconds=dedupe_window_seconds)
    deduped_removed = after_noise["duplicate_storm_count"]
    final_pages = max(0, len(remaining) - deduped_removed)
    total = len(alerts)
    saved = total - final_pages
    saved_pct = round((saved / total) * 100.0, 1) if total > 0 else 0.0

    return {
        "original_pages": total,
        "muted_removed": muted_removed,
        "deduped_removed": deduped_removed,
        "projected_pages": final_pages,
        "pages_saved": saved,
        "reduction_pct": saved_pct,
    }


def render_fatigue_markdown(alerts: list[dict[str, Any]], title: str = "On-Call Fatigue Report") -> dict[str, Any]:
    """Render a crisp Markdown report summarizing noise, flapping, and recommendations."""
    summary = analyze_alert_noise(alerts)
    top = rank_noisy_alerts(alerts, top_n=5)["top_noisy"]
    flap = detect_flapping_rules(alerts)["flapping_rules"]
    lines = [
        f"# {title}",
        "",
        f"- Total Pages: **{summary['total_pages']}** | Fatigue Score: **{summary['fatigue_score']}/100** (`{summary['band']}`)",
        f"- Actionable: `{summary['actionable_pct']}%` | Duplicate Storms: `{summary['duplicate_storm_pct']}%` | Off-Hours: `{summary['off_hours_pct']}%`",
        "",
        "## Top Noisy Rules",
        "",
        "| Rule | Pages | Actionable % | Off-Hours | Noise Score | Action |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in top:
        lines.append(
            f"| {row['rule']} | {row['total_pages']} | {row['actionable_pct']}% | "
            f"{row['off_hours_pages']} | {row['noise_score']} | `{row['recommendation']}` |"
        )
    if flap:
        lines.extend(["", "## Flapping Rules", ""])
        for f in flap:
            lines.append(f"- `{f['rule']}`: {f['transitions']} state transitions ({f['recommendation']})")
    return {"format": "markdown", "fatigue_score": summary["fatigue_score"], "content": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "analyze_alert_noise":
            res = analyze_alert_noise(args["alerts"], int(args.get("storm_window_seconds", 600)))
        elif tool_name == "detect_flapping_rules":
            res = detect_flapping_rules(args["alerts"], int(args.get("min_transitions", 4)))
        elif tool_name == "rank_noisy_alerts":
            res = rank_noisy_alerts(args["alerts"], int(args.get("top_n", 10)))
        elif tool_name == "simulate_tuning_impact":
            res = simulate_tuning_impact(
                args["alerts"],
                args.get("mute_rules"),
                int(args.get("dedupe_window_seconds", 600)),
            )
        elif tool_name == "render_fatigue_markdown":
            res = render_fatigue_markdown(args["alerts"], str(args.get("title", "On-Call Fatigue Report")))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Alerting noise and pager fatigue analyzer")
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
