"""Pure-stdlib meeting ROI, attendee-hour cost, and async-replacement calculator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-meeting-cost-calc"

_CADENCE_PER_YEAR: dict[str, int] = {
    "once": 1,
    "daily": 250,
    "weekly": 52,
    "biweekly": 26,
    "monthly": 12,
    "quarterly": 4,
}
_DEFAULT_TIER_RATES: dict[str, float] = {
    "exec": 220.0,
    "lead": 140.0,
    "senior": 110.0,
    "ic": 80.0,
    "ops": 75.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_meeting_cost",
        "description": "Compute single-meeting and annualized cost with prep overhead and cost per decision.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "duration_minutes": {"type": "number"},
                "attendee_count": {"type": "integer"},
                "hourly_rate": {"type": "number"},
                "attendees": {"type": "array", "items": {"type": "object"}},
                "cadence": {"type": "string", "enum": list(_CADENCE_PER_YEAR.keys())},
                "prep_minutes_per_person": {"type": "number"},
                "decisions_expected": {"type": "integer"},
                "currency": {"type": "string"},
            },
            "required": ["duration_minutes"],
        },
    },
    {
        "name": "evaluate_async_replacement",
        "description": "Recommend whether a meeting should stay live, be trimmed, or convert to async.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "duration_minutes": {"type": "number"},
                "attendee_count": {"type": "integer"},
                "hourly_rate": {"type": "number"},
                "attendees": {"type": "array", "items": {"type": "object"}},
                "cadence": {"type": "string"},
                "meeting_type": {"type": "string"},
                "decisions_expected": {"type": "integer"},
                "has_agenda": {"type": "boolean"},
            },
            "required": ["duration_minutes"],
        },
    },
    {
        "name": "audit_calendar_portfolio",
        "description": "Audit a list of recurring meetings and rank them by annual burn and async savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "meetings": {"type": "array", "items": {"type": "object"}},
                "currency": {"type": "string"},
            },
            "required": ["meetings"],
        },
    },
    {
        "name": "simulate_meeting_savings",
        "description": "Compare a baseline meeting configuration against a leaner or async-converted scenario.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline": {"type": "object"},
                "optimized": {"type": "object"},
            },
            "required": ["baseline", "optimized"],
        },
    },
    {
        "name": "render_cost_report",
        "description": "Render a single meeting calc or calendar portfolio audit as Markdown or JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "fmt": {"type": "string", "enum": ["markdown", "json"]},
                "title": {"type": "string"},
            },
            "required": ["payload"],
        },
    },
]


def _resolve_attendee_rates(
    attendee_count: int | None,
    hourly_rate: float | None,
    attendees: list[dict[str, Any]] | None,
) -> tuple[int, float]:
    """Return (count, total_hourly_rate) using either explicit attendee tiers or blended rate."""
    if attendees is not None:
        if not isinstance(attendees, list) or not attendees:
            raise ValueError("attendees must be a non-empty list of objects")
        total_rate = 0.0
        for a in attendees:
            if not isinstance(a, dict):
                continue
            if "hourly_rate" in a:
                rate = float(a["hourly_rate"])
            else:
                tier = str(a.get("tier", "ic")).strip().lower()
                rate = _DEFAULT_TIER_RATES.get(tier, 85.0)
            if rate < 0:
                raise ValueError("hourly_rate must be >= 0")
            total_rate += rate
        return len(attendees), total_rate

    if attendee_count is None or attendee_count <= 0:
        raise ValueError("Provide either attendees list or positive attendee_count")
    rate = float(hourly_rate) if hourly_rate is not None else 90.0
    if rate < 0:
        raise ValueError("hourly_rate must be >= 0")
    return int(attendee_count), rate * int(attendee_count)


def calc_meeting_cost(
    duration_minutes: float,
    attendee_count: int | None = None,
    hourly_rate: float | None = None,
    attendees: list[dict[str, Any]] | None = None,
    cadence: str = "once",
    prep_minutes_per_person: float = 5.0,
    decisions_expected: int = 1,
    currency: str = "USD",
) -> dict[str, Any]:
    """Calculate single-session and annualized meeting costs with prep overhead."""
    if duration_minutes <= 0:
        raise ValueError("duration_minutes must be positive")
    if prep_minutes_per_person < 0:
        raise ValueError("prep_minutes_per_person must be >= 0")
    cad_key = cadence.strip().lower()
    if cad_key not in _CADENCE_PER_YEAR:
        raise ValueError(f"Unknown cadence '{cadence}'; expected one of {list(_CADENCE_PER_YEAR.keys())}")
    count, total_hourly = _resolve_attendee_rates(attendee_count, hourly_rate, attendees)

    live_hours = duration_minutes / 60.0
    prep_hours = prep_minutes_per_person / 60.0
    live_cost = live_hours * total_hourly
    prep_cost = prep_hours * total_hourly
    session_cost = live_cost + prep_cost
    attendee_hours = (live_hours + prep_hours) * count
    runs_per_year = _CADENCE_PER_YEAR[cad_key]
    annual_cost = session_cost * runs_per_year
    annual_hours = attendee_hours * runs_per_year
    cost_per_decision = round(session_cost / decisions_expected, 2) if decisions_expected > 0 else None

    return {
        "currency": currency,
        "attendee_count": count,
        "duration_minutes": float(duration_minutes),
        "prep_minutes_per_person": float(prep_minutes_per_person),
        "cadence": cad_key,
        "runs_per_year": runs_per_year,
        "session_attendee_hours": round(attendee_hours, 2),
        "live_cost": round(live_cost, 2),
        "prep_cost": round(prep_cost, 2),
        "session_cost": round(session_cost, 2),
        "annual_attendee_hours": round(annual_hours, 2),
        "annual_cost": round(annual_cost, 2),
        "decisions_expected": int(decisions_expected),
        "cost_per_decision": cost_per_decision,
    }


def evaluate_async_replacement(
    duration_minutes: float,
    title: str = "Meeting",
    attendee_count: int | None = None,
    hourly_rate: float | None = None,
    attendees: list[dict[str, Any]] | None = None,
    cadence: str = "weekly",
    meeting_type: str = "discussion",
    decisions_expected: int = 1,
    has_agenda: bool = True,
) -> dict[str, Any]:
    """Evaluate meeting ROI and recommend async conversion, trimming, or keeping live."""
    cost = calc_meeting_cost(
        duration_minutes=duration_minutes,
        attendee_count=attendee_count,
        hourly_rate=hourly_rate,
        attendees=attendees,
        cadence=cadence,
        decisions_expected=decisions_expected,
    )
    mtype = meeting_type.strip().lower()
    async_score = 0
    reasons: list[str] = []

    if mtype in ("status_update", "standup", "fyi", "readout", "report"):
        async_score += 45
        reasons.append("informational_format_suits_async")
    if decisions_expected == 0:
        async_score += 30
        reasons.append("no_decisions_expected")
    if cost["attendee_count"] >= 8:
        async_score += 18
        reasons.append("large_attendee_list")
    if not has_agenda:
        async_score += 12
        reasons.append("missing_agenda")
    if cost["duration_minutes"] >= 60 and mtype != "workshop":
        async_score += 10
        reasons.append("long_duration")

    async_score = min(100, async_score)
    if async_score >= 60:
        recommendation = "convert_to_async"
        savings_ratio = 0.70
    elif async_score >= 35:
        recommendation = "trim_duration_or_attendees"
        savings_ratio = 0.35
    else:
        recommendation = "keep_live"
        savings_ratio = 0.0

    est_savings = round(cost["annual_cost"] * savings_ratio, 2)
    return {
        "title": title,
        "meeting_type": mtype,
        "async_suitability_score": async_score,
        "recommendation": recommendation,
        "estimated_annual_savings": est_savings,
        "estimated_hours_saved_year": round(cost["annual_attendee_hours"] * savings_ratio, 2),
        "reasons": reasons,
        "cost": cost,
    }


def audit_calendar_portfolio(meetings: list[dict[str, Any]], currency: str = "USD") -> dict[str, Any]:
    """Audit a portfolio of recurring meetings and rank by annual savings potential."""
    if not isinstance(meetings, list) or not meetings:
        raise ValueError("meetings must be a non-empty list of objects")
    items: list[dict[str, Any]] = []
    for idx, m in enumerate(meetings, start=1):
        ev = evaluate_async_replacement(
            duration_minutes=float(m["duration_minutes"]),
            title=str(m.get("title", f"Meeting {idx}")),
            attendee_count=m.get("attendee_count"),
            hourly_rate=m.get("hourly_rate"),
            attendees=m.get("attendees"),
            cadence=str(m.get("cadence", "weekly")),
            meeting_type=str(m.get("meeting_type", "discussion")),
            decisions_expected=int(m.get("decisions_expected", 1)),
            has_agenda=bool(m.get("has_agenda", True)),
        )
        items.append(ev)

    items.sort(key=lambda x: (-x["estimated_annual_savings"], -x["cost"]["annual_cost"]))
    total_annual = round(sum(i["cost"]["annual_cost"] for i in items), 2)
    total_savings = round(sum(i["estimated_annual_savings"] for i in items), 2)
    return {
        "currency": currency,
        "meeting_count": len(items),
        "total_annual_cost": total_annual,
        "total_estimated_savings": total_savings,
        "savings_pct": round((total_savings / total_annual) * 100.0, 1) if total_annual > 0 else 0.0,
        "meetings": items,
    }


def simulate_meeting_savings(baseline: dict[str, Any], optimized: dict[str, Any]) -> dict[str, Any]:
    """Compare baseline vs optimized meeting configurations."""
    base_cost = calc_meeting_cost(**baseline)
    opt_cost = calc_meeting_cost(**optimized)
    annual_delta = round(base_cost["annual_cost"] - opt_cost["annual_cost"], 2)
    pct = round((annual_delta / base_cost["annual_cost"]) * 100.0, 1) if base_cost["annual_cost"] > 0 else 0.0
    return {
        "baseline_annual_cost": base_cost["annual_cost"],
        "optimized_annual_cost": opt_cost["annual_cost"],
        "annual_savings": annual_delta,
        "savings_pct": pct,
        "hours_saved_year": round(base_cost["annual_attendee_hours"] - opt_cost["annual_attendee_hours"], 2),
    }


def render_cost_report(
    payload: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Meeting Cost & ROI Report",
) -> dict[str, Any]:
    """Render a portfolio audit or single meeting calc as Markdown or JSON."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **payload}, ensure_ascii=False, indent=2)}

    lines = [f"# {title}", ""]
    if "meetings" in payload:
        cur = payload.get("currency", "USD")
        lines.extend([
            f"- **Total Annual Burn**: {cur} {payload.get('total_annual_cost', 0):,.2f}",
            f"- **Estimated Async Savings**: {cur} {payload.get('total_estimated_savings', 0):,.2f} ({payload.get('savings_pct', 0)}%)",
            "",
            "| Meeting | Annual Cost | Recommendation | Est. Savings |",
            "| --- | ---: | --- | ---: |",
        ])
        for m in payload["meetings"]:
            lines.append(f"| {m['title']} | {m['cost']['annual_cost']:,.2f} | `{m['recommendation']}` | {m['estimated_annual_savings']:,.2f} |")
    else:
        lines.extend([
            f"- **Session Cost**: {payload.get('currency', 'USD')} {payload.get('session_cost', 0):,.2f} ({payload.get('session_attendee_hours', 0)} hrs)",
            f"- **Annualized Burn**: {payload.get('currency', 'USD')} {payload.get('annual_cost', 0):,.2f} ({payload.get('runs_per_year', 1)}x/yr)",
        ])
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "calc_meeting_cost":
            result = calc_meeting_cost(
                duration_minutes=float(payload["duration_minutes"]),
                attendee_count=payload.get("attendee_count"),
                hourly_rate=payload.get("hourly_rate"),
                attendees=payload.get("attendees"),
                cadence=str(payload.get("cadence", "once")),
                prep_minutes_per_person=float(payload.get("prep_minutes_per_person", 5.0)),
                decisions_expected=int(payload.get("decisions_expected", 1)),
                currency=str(payload.get("currency", "USD")),
            )
        elif name == "evaluate_async_replacement":
            result = evaluate_async_replacement(
                duration_minutes=float(payload["duration_minutes"]),
                title=str(payload.get("title", "Meeting")),
                attendee_count=payload.get("attendee_count"),
                hourly_rate=payload.get("hourly_rate"),
                attendees=payload.get("attendees"),
                cadence=str(payload.get("cadence", "weekly")),
                meeting_type=str(payload.get("meeting_type", "discussion")),
                decisions_expected=int(payload.get("decisions_expected", 1)),
                has_agenda=bool(payload.get("has_agenda", True)),
            )
        elif name == "audit_calendar_portfolio":
            result = audit_calendar_portfolio(payload["meetings"], str(payload.get("currency", "USD")))
        elif name == "simulate_meeting_savings":
            result = simulate_meeting_savings(payload["baseline"], payload["optimized"])
        elif name == "render_cost_report":
            result = render_cost_report(
                payload["payload"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Meeting Cost & ROI Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Meeting cost, ROI, and async-replacement calculator")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON argument object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        args_obj = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, args_obj)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
