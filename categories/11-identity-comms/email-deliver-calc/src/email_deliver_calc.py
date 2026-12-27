"""Pure-stdlib email domain and sender-pool warm-up ramp and deliverability planner."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-email-deliver-calc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_warmup_schedule",
        "description": "Compute daily and hourly email warm-up volume ramp schedule up to target volume.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_daily_volume": {"type": "integer"},
                "start_volume": {"type": "integer"},
                "multiplier": {"type": "number"},
                "max_days": {"type": "integer"},
                "active_hours_per_day": {"type": "integer"},
            },
            "required": ["target_daily_volume"],
        },
    },
    {
        "name": "evaluate_warmup_health",
        "description": "Evaluate warm-up bounce/complaint/open stats and emit proceed, hold, or pause triggers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "daily_stats": {"type": "array", "items": {"type": "object"}},
                "max_bounce_pct": {"type": "number"},
                "max_complaint_pct": {"type": "number"},
                "min_open_pct": {"type": "number"},
            },
            "required": ["daily_stats"],
        },
    },
    {
        "name": "compute_hourly_pacing",
        "description": "Split a daily volume quota across active hours using even or business_bell curves.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "daily_volume": {"type": "integer"},
                "active_hours": {"type": "integer"},
                "peak_weight_curve": {"type": "string", "enum": ["even", "business_bell"]},
            },
            "required": ["daily_volume"],
        },
    },
    {
        "name": "estimate_readiness_day",
        "description": "Compare full-volume readiness day across conservative, standard, and aggressive ramps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_daily_volume": {"type": "integer"},
                "start_volume": {"type": "integer"},
                "multiplier": {"type": "number"},
            },
            "required": ["target_daily_volume"],
        },
    },
    {
        "name": "render_warmup_markdown",
        "description": "Render a clean Markdown table of the email warm-up ramp schedule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_daily_volume": {"type": "integer"},
                "start_volume": {"type": "integer"},
                "multiplier": {"type": "number"},
                "active_hours_per_day": {"type": "integer"},
                "title": {"type": "string"},
            },
            "required": ["target_daily_volume"],
        },
    },
]


def _round_nice(val: float) -> int:
    if val < 100:
        return int(round(val))
    if val < 1000:
        return int(round(val / 10.0) * 10)
    return int(round(val / 50.0) * 50)


def generate_warmup_schedule(
    target_daily_volume: int,
    start_volume: int = 50,
    multiplier: float = 1.5,
    max_days: int = 30,
    active_hours_per_day: int = 12,
) -> dict[str, Any]:
    """Generate a daily and hourly volume ramp schedule up to target_daily_volume."""
    target = int(target_daily_volume)
    start = int(start_volume)
    mult = float(multiplier)
    cap_days = int(max_days)
    hours = int(active_hours_per_day)

    if target < 1 or start < 1:
        raise ValueError("target_daily_volume and start_volume must be positive integers")
    if mult <= 1.0:
        raise ValueError("multiplier must be strictly greater than 1.0")
    if cap_days < 1 or hours < 1 or hours > 24:
        raise ValueError("max_days must be >= 1 and active_hours_per_day must be in 1..24")

    schedule: list[dict[str, Any]] = []
    current = min(start, target)
    cumulative = 0
    readiness_day: int | None = None

    for day in range(1, cap_days + 1):
        cap = min(target, _round_nice(current) if day > 1 else current)
        if cap >= target and readiness_day is None:
            readiness_day = day
        cumulative += cap
        hourly = math.ceil(cap / hours)
        per_minute = round(hourly / 60.0, 2)
        schedule.append({
            "day": day,
            "daily_cap": cap,
            "hourly_cap": hourly,
            "per_minute_rate": per_minute,
            "cumulative_volume": cumulative,
            "pct_of_target": round((cap / target) * 100.0, 1),
        })
        if cap >= target:
            break
        next_val = max(current + 1.0, current * mult)
        current = min(float(target), next_val)

    return {
        "target_daily_volume": target,
        "start_volume": start,
        "multiplier": mult,
        "active_hours_per_day": hours,
        "reached_target": readiness_day is not None,
        "readiness_day": readiness_day,
        "days_scheduled": len(schedule),
        "total_warmup_volume": cumulative,
        "schedule": schedule,
    }


def evaluate_warmup_health(
    daily_stats: list[dict[str, Any]],
    max_bounce_pct: float = 2.0,
    max_complaint_pct: float = 0.1,
    min_open_pct: float = 15.0,
) -> dict[str, Any]:
    """Audit observed warm-up telemetry and emit proceed, hold, or pause recommendations."""
    if not isinstance(daily_stats, list) or not daily_stats:
        raise ValueError("daily_stats must be a non-empty list")

    days_evaluated: list[dict[str, Any]] = []
    pause_triggers: list[str] = []
    hold_triggers: list[str] = []

    for idx, row in enumerate(daily_stats):
        if not isinstance(row, dict):
            continue
        day_label = row.get("day", idx + 1)
        sent = max(0, int(row.get("sent", 0)))
        bounces = max(0, int(row.get("bounces", 0)))
        complaints = max(0, int(row.get("complaints", 0)))
        opens = max(0, int(row.get("opens", 0)))
        deferrals = max(0, int(row.get("deferrals", 0)))

        denom = max(1, sent)
        bounce_pct = round((bounces / denom) * 100.0, 2) if sent > 0 else 0.0
        complaint_pct = round((complaints / denom) * 100.0, 3) if sent > 0 else 0.0
        open_pct = round((opens / denom) * 100.0, 2) if sent > 0 else 0.0
        defer_pct = round((deferrals / denom) * 100.0, 2) if sent > 0 else 0.0

        day_status = "proceed"
        if complaint_pct > float(max_complaint_pct) or bounce_pct > float(max_bounce_pct) * 1.5:
            day_status = "pause"
            pause_triggers.append(f"Day {day_label}: bounce={bounce_pct}%, complaint={complaint_pct}% breached critical ceiling")
        elif bounce_pct > float(max_bounce_pct) or defer_pct >= 10.0 or (sent >= 50 and open_pct < float(min_open_pct)):
            day_status = "hold"
            hold_triggers.append(f"Day {day_label}: bounce={bounce_pct}%, open={open_pct}%, defer={defer_pct}% requires holding volume")

        days_evaluated.append({
            "day": day_label,
            "sent": sent,
            "bounce_pct": bounce_pct,
            "complaint_pct": complaint_pct,
            "open_pct": open_pct,
            "deferral_pct": defer_pct,
            "status": day_status,
        })

    if pause_triggers:
        action = "pause"
    elif hold_triggers:
        action = "hold"
    else:
        action = "proceed"

    return {
        "recommended_action": action,
        "days_checked": len(days_evaluated),
        "pause_triggers": pause_triggers,
        "hold_triggers": hold_triggers,
        "days": days_evaluated,
    }


def compute_hourly_pacing(
    daily_volume: int,
    active_hours: int = 12,
    peak_weight_curve: str = "even",
) -> dict[str, Any]:
    """Distribute a daily sending quota across active hours."""
    vol = int(daily_volume)
    hrs = int(active_hours)
    curve = (peak_weight_curve or "even").strip().lower()
    if vol < 1 or hrs < 1 or hrs > 24:
        raise ValueError("daily_volume must be >= 1 and active_hours in 1..24")
    if curve not in ("even", "business_bell"):
        raise ValueError("peak_weight_curve must be 'even' or 'business_bell'")

    if curve == "even":
        weights = [1.0] * hrs
    else:
        center = (hrs - 1) / 2.0
        spread = max(1.0, hrs / 3.0)
        weights = [math.exp(-0.5 * ((i - center) / spread) ** 2) for i in range(hrs)]

    total_w = sum(weights)
    raw_allocs = [vol * (w / total_w) for w in weights]
    int_allocs = [int(math.floor(x)) for x in raw_allocs]
    remainder = vol - sum(int_allocs)
    frac_order = sorted(range(hrs), key=lambda i: -(raw_allocs[i] - int_allocs[i]))
    for i in frac_order[:remainder]:
        int_allocs[i] += 1

    slots = [
        {"hour_index": i + 1, "quota": q, "per_minute_cap": round(q / 60.0, 2)}
        for i, q in enumerate(int_allocs)
    ]
    return {
        "daily_volume": vol,
        "active_hours": hrs,
        "curve": curve,
        "peak_hour_quota": max(int_allocs),
        "allocated_total": sum(int_allocs),
        "hours": slots,
    }


def estimate_readiness_day(
    target_daily_volume: int,
    start_volume: int = 50,
    multiplier: float = 1.5,
) -> dict[str, Any]:
    """Compare full-volume readiness day across standard ramp profiles."""
    custom = generate_warmup_schedule(target_daily_volume, start_volume, multiplier, max_days=120)
    profiles = {}
    for label, mult in (("conservative", 1.25), ("standard", 1.5), ("aggressive", 2.0)):
        sim = generate_warmup_schedule(target_daily_volume, start_volume, mult, max_days=120)
        profiles[label] = {
            "multiplier": mult,
            "readiness_day": sim["readiness_day"],
            "total_warmup_volume": sim["total_warmup_volume"],
        }
    return {
        "target_daily_volume": int(target_daily_volume),
        "start_volume": int(start_volume),
        "custom_multiplier": float(multiplier),
        "custom_readiness_day": custom["readiness_day"],
        "profiles": profiles,
    }


def render_warmup_markdown(
    target_daily_volume: int,
    start_volume: int = 50,
    multiplier: float = 1.5,
    active_hours_per_day: int = 12,
    title: str = "Email Warm-Up Ramp Schedule",
) -> dict[str, Any]:
    """Render a clean Markdown schedule table for the warm-up ramp."""
    plan = generate_warmup_schedule(target_daily_volume, start_volume, multiplier, active_hours_per_day=active_hours_per_day)
    lines = [
        f"# {title}",
        "",
        f"- Target: **{plan['target_daily_volume']}/day** | Start: `{plan['start_volume']}` | Multiplier: `{plan['multiplier']}x` | Readiness Day: `{plan['readiness_day']}`",
        "- Safety Ceilings: Keep bounce rate `<= 2.0%` and complaint rate `<= 0.1%`.",
        "",
        "| Day | Daily Cap | Hourly Cap | Per Min | % Target | Cumulative |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in plan["schedule"]:
        lines.append(
            f"| {row['day']} | {row['daily_cap']} | {row['hourly_cap']} | {row['per_minute_rate']} | "
            f"{row['pct_of_target']}% | {row['cumulative_volume']} |"
        )
    return {"format": "markdown", "readiness_day": plan["readiness_day"], "content": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_warmup_schedule":
            res = generate_warmup_schedule(
                int(args["target_daily_volume"]),
                int(args.get("start_volume", 50)),
                float(args.get("multiplier", 1.5)),
                int(args.get("max_days", 30)),
                int(args.get("active_hours_per_day", 12)),
            )
        elif tool_name == "evaluate_warmup_health":
            res = evaluate_warmup_health(
                args["daily_stats"],
                float(args.get("max_bounce_pct", 2.0)),
                float(args.get("max_complaint_pct", 0.1)),
                float(args.get("min_open_pct", 15.0)),
            )
        elif tool_name == "compute_hourly_pacing":
            res = compute_hourly_pacing(
                int(args["daily_volume"]),
                int(args.get("active_hours", 12)),
                str(args.get("peak_weight_curve", "even")),
            )
        elif tool_name == "estimate_readiness_day":
            res = estimate_readiness_day(
                int(args["target_daily_volume"]),
                int(args.get("start_volume", 50)),
                float(args.get("multiplier", 1.5)),
            )
        elif tool_name == "render_warmup_markdown":
            res = render_warmup_markdown(
                int(args["target_daily_volume"]),
                int(args.get("start_volume", 50)),
                float(args.get("multiplier", 1.5)),
                int(args.get("active_hours_per_day", 12)),
                str(args.get("title", "Email Warm-Up Ramp Schedule")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Email warm-up ramp planner")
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
