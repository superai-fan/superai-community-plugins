"""Pure-stdlib multi-ISP email sender warm-up ramp and complaint-ceiling planner."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-email-warmup-plan"

RAMP_PROFILES: dict[str, dict[str, float]] = {
    "conservative": {"growth_factor": 1.35, "max_bounce_rate": 0.015, "max_complaint_rate": 0.001, "min_open_rate": 0.15},
    "balanced": {"growth_factor": 1.60, "max_bounce_rate": 0.020, "max_complaint_rate": 0.002, "min_open_rate": 0.12},
    "aggressive": {"growth_factor": 2.00, "max_bounce_rate": 0.025, "max_complaint_rate": 0.003, "min_open_rate": 0.10},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_warmup_schedule",
        "description": "Build a daily volume ramp schedule from start_daily to target_daily for an ISP or domain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_daily": {"type": "integer", "minimum": 1},
                "start_daily": {"type": "integer", "minimum": 1},
                "profile": {"type": "string", "enum": ["conservative", "balanced", "aggressive"]},
                "isp": {"type": "string"},
                "max_days": {"type": "integer", "minimum": 1, "maximum": 120},
            },
            "required": ["target_daily"],
        },
    },
    {
        "name": "evaluate_warmup_checkpoint",
        "description": "Evaluate daily bounce, complaint, and open rates to return advance, hold, step_back, or pause.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sent": {"type": "integer", "minimum": 1},
                "bounces": {"type": "integer", "minimum": 0},
                "complaints": {"type": "integer", "minimum": 0},
                "opens": {"type": "integer", "minimum": 0},
                "profile": {"type": "string", "enum": ["conservative", "balanced", "aggressive"]},
            },
            "required": ["sent", "bounces", "complaints"],
        },
    },
    {
        "name": "compare_isp_ramps",
        "description": "Compare warm-up completion days and cumulative volume across multiple ISP configs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "isps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["isps"],
        },
    },
    {
        "name": "estimate_completion_day",
        "description": "Compute exact day index required to reach target_daily safely.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_daily": {"type": "integer", "minimum": 1},
                "start_daily": {"type": "integer", "minimum": 1},
                "profile": {"type": "string", "enum": ["conservative", "balanced", "aggressive"]},
            },
            "required": ["target_daily"],
        },
    },
    {
        "name": "render_warmup_markdown",
        "description": "Export a concise Markdown table for a daily email warm-up ramp schedule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_daily": {"type": "integer", "minimum": 1},
                "start_daily": {"type": "integer", "minimum": 1},
                "profile": {"type": "string", "enum": ["conservative", "balanced", "aggressive"]},
                "isp": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["target_daily"],
        },
    },
]


def _get_profile(profile: str) -> dict[str, float]:
    key = str(profile).strip().lower()
    if key not in RAMP_PROFILES:
        raise ValueError(f"Unsupported profile: '{profile}'")
    return RAMP_PROFILES[key]


def build_warmup_schedule(
    target_daily: int,
    start_daily: int = 100,
    profile: str = "balanced",
    isp: str = "default",
    max_days: int = 60,
) -> dict[str, Any]:
    """Generate a daily volume ramp plan capped at target_daily."""
    target = int(target_daily)
    start = int(start_daily)
    if target <= 0 or start <= 0:
        raise ValueError("target_daily and start_daily must be positive")
    cfg = _get_profile(profile)
    growth = cfg["growth_factor"]

    days: list[dict[str, Any]] = []
    cur = min(start, target)
    cumulative = 0
    for day in range(1, int(max_days) + 1):
        cumulative += cur
        pct = round((cur / target) * 100.0, 2)
        days.append({
            "day": day,
            "daily_cap": cur,
            "cumulative_volume": cumulative,
            "pct_of_target": pct,
        })
        if cur >= target:
            break
        nxt = max(cur + 1, int(math.ceil(cur * growth)))
        cur = min(target, nxt)

    return {
        "isp": str(isp),
        "profile": str(profile).lower(),
        "start_daily": min(start, target),
        "target_daily": target,
        "days_to_target": len(days),
        "reached_target": days[-1]["daily_cap"] >= target,
        "cumulative_volume": cumulative,
        "ceilings": {
            "max_bounce_rate": cfg["max_bounce_rate"],
            "max_complaint_rate": cfg["max_complaint_rate"],
            "min_open_rate": cfg["min_open_rate"],
        },
        "schedule": days,
    }


def evaluate_warmup_checkpoint(
    sent: int,
    bounces: int,
    complaints: int,
    opens: int = 0,
    profile: str = "balanced",
) -> dict[str, Any]:
    """Gate the next warm-up day based on actual bounce, complaint, and open rates."""
    s = int(sent)
    b = int(bounces)
    c = int(complaints)
    o = int(opens)
    if s <= 0 or b < 0 or c < 0 or o < 0:
        raise ValueError("sent must be positive and counts cannot be negative")
    cfg = _get_profile(profile)

    bounce_rate = round(b / s, 5)
    complaint_rate = round(c / s, 5)
    open_rate = round(o / s, 5)
    reasons: list[str] = []

    if complaint_rate >= cfg["max_complaint_rate"] * 2 or bounce_rate >= cfg["max_bounce_rate"] * 2:
        action = "pause"
        reasons.append("severe_reputation_ceiling_breach")
    elif complaint_rate >= cfg["max_complaint_rate"] or bounce_rate >= cfg["max_bounce_rate"]:
        action = "step_back"
        if complaint_rate >= cfg["max_complaint_rate"]:
            reasons.append(f"complaint_rate:{complaint_rate}>={cfg['max_complaint_rate']}")
        if bounce_rate >= cfg["max_bounce_rate"]:
            reasons.append(f"bounce_rate:{bounce_rate}>={cfg['max_bounce_rate']}")
    elif o > 0 and open_rate < cfg["min_open_rate"]:
        action = "hold"
        reasons.append(f"low_open_rate:{open_rate}<{cfg['min_open_rate']}")
    else:
        action = "advance"
        reasons.append("within_all_ceilings")

    return {
        "profile": str(profile).lower(),
        "action": action,
        "bounce_rate": bounce_rate,
        "complaint_rate": complaint_rate,
        "open_rate": open_rate,
        "reasons": reasons,
    }


def compare_isp_ramps(isps: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare warm-up schedules across multiple ISP or domain targets."""
    if not isinstance(isps, list) or not isps:
        raise ValueError("isps must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for idx, spec in enumerate(isps):
        if not isinstance(spec, dict):
            raise ValueError(f"isps[{idx}] must be an object")
        sched = build_warmup_schedule(
            target_daily=int(spec["target_daily"]),
            start_daily=int(spec.get("start_daily", 100)),
            profile=str(spec.get("profile", "balanced")),
            isp=str(spec.get("isp", f"isp-{idx + 1}")),
        )
        rows.append({
            "isp": sched["isp"],
            "profile": sched["profile"],
            "target_daily": sched["target_daily"],
            "days_to_target": sched["days_to_target"],
            "cumulative_volume": sched["cumulative_volume"],
        })
    rows.sort(key=lambda r: (r["days_to_target"], r["isp"]))
    return {
        "isp_count": len(rows),
        "slowest_isp": rows[-1]["isp"],
        "max_days_to_target": rows[-1]["days_to_target"],
        "total_cumulative_volume": sum(r["cumulative_volume"] for r in rows),
        "comparison": rows,
    }


def estimate_completion_day(
    target_daily: int,
    start_daily: int = 100,
    profile: str = "balanced",
) -> dict[str, Any]:
    """Calculate days needed to reach target_daily under the selected ramp profile."""
    sched = build_warmup_schedule(target_daily=target_daily, start_daily=start_daily, profile=profile, max_days=120)
    return {
        "profile": sched["profile"],
        "start_daily": sched["start_daily"],
        "target_daily": sched["target_daily"],
        "days_to_target": sched["days_to_target"],
        "cumulative_volume": sched["cumulative_volume"],
    }


def render_warmup_markdown(
    target_daily: int,
    start_daily: int = 100,
    profile: str = "balanced",
    isp: str = "default",
    title: str = "Email Warm-Up Ramp Schedule",
) -> dict[str, Any]:
    """Export a concise Markdown table of daily warm-up send caps."""
    sched = build_warmup_schedule(target_daily=target_daily, start_daily=start_daily, profile=profile, isp=isp)
    lines = [
        f"# {title}",
        "",
        f"- ISP: `{sched['isp']}` | Profile: `{sched['profile']}` | Target: {sched['target_daily']}/day | Days: {sched['days_to_target']}",
        f"- Ceilings: Bounce < {sched['ceilings']['max_bounce_rate']:.2%} | Complaint < {sched['ceilings']['max_complaint_rate']:.2%}",
        "",
        "| Day | Daily Cap | Cumulative | % of Target |",
        "| ---: | ---: | ---: | ---: |",
    ]
    for d in sched["schedule"]:
        lines.append(f"| {d['day']} | {d['daily_cap']} | {d['cumulative_volume']} | {d['pct_of_target']}% |")
    return {"format": "markdown", "content": "\n".join(lines), "days_to_target": sched["days_to_target"]}


_HANDLERS = {
    "build_warmup_schedule": build_warmup_schedule,
    "evaluate_warmup_checkpoint": evaluate_warmup_checkpoint,
    "compare_isp_ramps": compare_isp_ramps,
    "estimate_completion_day": estimate_completion_day,
    "render_warmup_markdown": render_warmup_markdown,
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
    parser = argparse.ArgumentParser(description="Multi-ISP email warm-up ramp planner")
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
