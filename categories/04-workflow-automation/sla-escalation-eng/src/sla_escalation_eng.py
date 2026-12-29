"""Pure-stdlib SLA/SLO business-hour timer, escalation router, and backlog compliance engine."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

PLUGIN_ID = "superai-sla-escalation-eng"

_VALID_MODES = ("24x7", "business_hours")
_DEFAULT_ESCALATIONS: list[dict[str, Any]] = [
    {"pct": 50, "level": "tier_1_warning", "notify": ["owner"], "action": "remind"},
    {"pct": 80, "level": "tier_2_critical", "notify": ["team_lead"], "action": "reassign_review"},
    {"pct": 100, "level": "tier_3_breach", "notify": ["manager", "oncall"], "action": "incident_page"},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_sla_deadline",
        "description": "Compute an SLA deadline from start_iso and target_minutes under 24x7 or business_hours mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start_iso": {"type": "string"},
                "target_minutes": {"type": "number", "minimum": 0},
                "mode": {"type": "string", "enum": list(_VALID_MODES)},
                "calendar": {"type": "object"},
            },
            "required": ["start_iso", "target_minutes"],
        },
    },
    {
        "name": "evaluate_ticket_sla",
        "description": "Evaluate elapsed minutes, remaining countdown, and threshold status for a ticket.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticket": {"type": "object"},
                "target_minutes": {"type": "number", "minimum": 1},
                "now_iso": {"type": "string"},
                "mode": {"type": "string", "enum": list(_VALID_MODES)},
                "calendar": {"type": "object"},
                "warning_pct": {"type": "number", "minimum": 0, "maximum": 100},
                "critical_pct": {"type": "number", "minimum": 0, "maximum": 100},
            },
            "required": ["ticket", "target_minutes", "now_iso"],
        },
    },
    {
        "name": "route_escalations",
        "description": "Route triggered escalation tiers and next-tier countdown for a ticket.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticket": {"type": "object"},
                "target_minutes": {"type": "number", "minimum": 1},
                "now_iso": {"type": "string"},
                "escalation_tiers": {"type": "array", "items": {"type": "object"}},
                "mode": {"type": "string", "enum": list(_VALID_MODES)},
                "calendar": {"type": "object"},
            },
            "required": ["ticket", "target_minutes", "now_iso"],
        },
    },
    {
        "name": "simulate_backlog_compliance",
        "description": "Simulate SLA compliance across a backlog of tickets and rank urgent triage items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tickets": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
                "now_iso": {"type": "string"},
            },
            "required": ["tickets", "policy", "now_iso"],
        },
    },
    {
        "name": "audit_sla_policy",
        "description": "Audit an SLA and escalation policy for missing tiers or misconfigurations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
]


def _parse_iso(ts: str) -> datetime:
    if not isinstance(ts, str) or not ts.strip():
        raise ValueError("timestamp must be a non-empty ISO-8601 string")
    raw = ts.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_calendar(calendar: dict[str, Any] | None) -> dict[str, Any]:
    cal = calendar or {}
    work_days = cal.get("work_days", [0, 1, 2, 3, 4])
    if not isinstance(work_days, list) or not work_days:
        raise ValueError("calendar.work_days must be a non-empty list of weekday ints (0=Mon..6=Sun)")
    start_hour = float(cal.get("start_hour", 9.0))
    end_hour = float(cal.get("end_hour", 17.0))
    if not (0.0 <= start_hour < end_hour <= 24.0):
        raise ValueError("calendar start_hour must be < end_hour within [0, 24]")
    holidays_raw = cal.get("holidays", [])
    holidays: set[date] = set()
    for h in holidays_raw:
        holidays.add(date.fromisoformat(str(h).strip()))
    start_t = time(int(start_hour), int((start_hour % 1) * 60))
    end_t = time(23, 59, 59) if end_hour == 24.0 else time(int(end_hour), int((end_hour % 1) * 60))
    return {
        "work_days": {int(d) for d in work_days},
        "start_time": start_t,
        "end_time": end_t,
        "start_hour": start_hour,
        "end_hour": end_hour,
        "holidays": holidays,
    }


def _day_window(day: date, cal: dict[str, Any]) -> tuple[datetime, datetime] | None:
    if day.weekday() not in cal["work_days"] or day in cal["holidays"]:
        return None
    w_start = datetime.combine(day, cal["start_time"], tzinfo=timezone.utc)
    if cal["end_hour"] == 24.0:
        w_end = datetime.combine(day + timedelta(days=1), time(0, 0), tzinfo=timezone.utc)
    else:
        w_end = datetime.combine(day, cal["end_time"], tzinfo=timezone.utc)
    return (w_start, w_end)


def _elapsed_minutes(start: datetime, end: datetime, mode: str, cal: dict[str, Any]) -> float:
    if mode not in _VALID_MODES:
        raise ValueError(f"mode must be one of {_VALID_MODES}")
    if end <= start:
        return 0.0
    if mode == "24x7":
        return (end - start).total_seconds() / 60.0

    total_sec = 0.0
    cursor_day = start.date()
    end_day = end.date()
    while cursor_day <= end_day:
        win = _day_window(cursor_day, cal)
        if win is not None:
            lo = max(start, win[0])
            hi = min(end, win[1])
            if hi > lo:
                total_sec += (hi - lo).total_seconds()
        cursor_day += timedelta(days=1)
    return total_sec / 60.0


def compute_sla_deadline(
    start_iso: str,
    target_minutes: float,
    mode: str = "24x7",
    calendar: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute exact SLA deadline under 24x7 or business_hours mode."""
    if mode not in _VALID_MODES:
        raise ValueError(f"mode must be one of {_VALID_MODES}")
    if target_minutes < 0:
        raise ValueError("target_minutes must be >= 0")

    start = _parse_iso(start_iso)
    if mode == "24x7" or target_minutes == 0:
        deadline = start + timedelta(minutes=target_minutes)
        return {
            "mode": mode,
            "start_iso": start.isoformat(),
            "target_minutes": round(float(target_minutes), 3),
            "deadline_iso": deadline.isoformat(),
            "calendar_span_minutes": round((deadline - start).total_seconds() / 60.0, 3),
        }

    cal = _parse_calendar(calendar)
    remaining_sec = float(target_minutes) * 60.0
    cursor_day = start.date()
    deadline = start
    for _ in range(3660):
        win = _day_window(cursor_day, cal)
        if win is not None:
            eff_start = max(start, win[0])
            if eff_start < win[1]:
                avail_sec = (win[1] - eff_start).total_seconds()
                if avail_sec >= remaining_sec:
                    deadline = eff_start + timedelta(seconds=remaining_sec)
                    remaining_sec = 0.0
                    break
                remaining_sec -= avail_sec
        cursor_day += timedelta(days=1)
    if remaining_sec > 0:
        raise ValueError("could not resolve deadline within 10 years on provided calendar")

    return {
        "mode": mode,
        "start_iso": start.isoformat(),
        "target_minutes": round(float(target_minutes), 3),
        "deadline_iso": deadline.isoformat(),
        "calendar_span_minutes": round((deadline - start).total_seconds() / 60.0, 3),
    }


def evaluate_ticket_sla(
    ticket: dict[str, Any],
    target_minutes: float,
    now_iso: str,
    mode: str = "24x7",
    calendar: dict[str, Any] | None = None,
    warning_pct: float = 50.0,
    critical_pct: float = 80.0,
) -> dict[str, Any]:
    """Evaluate elapsed SLA time, countdown, and threshold status for a single ticket."""
    if not isinstance(ticket, dict) or "created_at_iso" not in ticket:
        raise ValueError("ticket must be an object containing 'created_at_iso'")
    if target_minutes <= 0:
        raise ValueError("target_minutes must be > 0")
    if warning_pct >= critical_pct:
        raise ValueError("warning_pct must be < critical_pct")

    cal = _parse_calendar(calendar)
    created = _parse_iso(str(ticket["created_at_iso"]))
    resolved_raw = ticket.get("resolved_at_iso")
    stop_at = _parse_iso(str(resolved_raw)) if resolved_raw else _parse_iso(now_iso)
    paused = max(0.0, float(ticket.get("paused_minutes", 0.0)))

    raw_elapsed = _elapsed_minutes(created, stop_at, mode, cal)
    elapsed = max(0.0, raw_elapsed - paused)
    remaining = target_minutes - elapsed
    pct_used = (elapsed / target_minutes) * 100.0
    breached = elapsed > target_minutes

    if resolved_raw:
        status = "breached_resolved" if breached else "met"
    elif breached:
        status = "breached"
    elif pct_used >= critical_pct:
        status = "critical"
    elif pct_used >= warning_pct:
        status = "warning"
    else:
        status = "ok"

    deadline_info = compute_sla_deadline(created.isoformat(), target_minutes + paused, mode=mode, calendar=calendar)
    return {
        "ticket_id": str(ticket.get("id", "ticket")),
        "severity": str(ticket.get("severity", "p3")),
        "mode": mode,
        "status": status,
        "breached": breached,
        "resolved": bool(resolved_raw),
        "target_minutes": round(float(target_minutes), 3),
        "paused_minutes": round(paused, 3),
        "elapsed_minutes": round(elapsed, 3),
        "remaining_minutes": round(remaining, 3),
        "percent_consumed": round(pct_used, 2),
        "deadline_iso": deadline_info["deadline_iso"],
    }


def route_escalations(
    ticket: dict[str, Any],
    target_minutes: float,
    now_iso: str,
    escalation_tiers: list[dict[str, Any]] | None = None,
    mode: str = "24x7",
    calendar: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Determine triggered escalation tiers and next upcoming tier countdown."""
    tiers_raw = escalation_tiers if escalation_tiers is not None else _DEFAULT_ESCALATIONS
    if not isinstance(tiers_raw, list) or not tiers_raw:
        raise ValueError("escalation_tiers must be a non-empty list")

    tiers = sorted(tiers_raw, key=lambda t: float(t.get("pct", 0)))
    ev = evaluate_ticket_sla(ticket, target_minutes, now_iso, mode=mode, calendar=calendar)
    pct_used = ev["percent_consumed"]

    triggered: list[dict[str, Any]] = []
    upcoming: list[dict[str, Any]] = []
    for t in tiers:
        thr_pct = float(t.get("pct", 0))
        entry = {
            "level": str(t.get("level", f"tier_{int(thr_pct)}")),
            "threshold_pct": thr_pct,
            "notify": list(t.get("notify", [])),
            "action": str(t.get("action", "notify")),
        }
        if pct_used >= thr_pct and not ev["resolved"]:
            triggered.append(entry)
        elif not ev["resolved"]:
            minutes_until = max(0.0, (thr_pct / 100.0) * target_minutes - ev["elapsed_minutes"])
            upcoming.append({**entry, "minutes_until": round(minutes_until, 3)})

    active = triggered[-1] if triggered else None
    next_tier = upcoming[0] if upcoming else None
    return {
        "ticket_id": ev["ticket_id"],
        "status": ev["status"],
        "percent_consumed": pct_used,
        "triggered_count": len(triggered),
        "active_escalation": active,
        "triggered_tiers": triggered,
        "next_tier": next_tier,
    }


def simulate_backlog_compliance(
    tickets: list[dict[str, Any]],
    policy: dict[str, Any],
    now_iso: str,
) -> dict[str, Any]:
    """Simulate SLA compliance across a backlog and emit urgency-sorted triage queue."""
    if not isinstance(tickets, list) or not isinstance(policy, dict):
        raise ValueError("tickets must be a list and policy must be an object")

    targets = policy.get("targets_minutes", {})
    if not isinstance(targets, dict) or not targets:
        raise ValueError("policy.targets_minutes must be a non-empty object")
    mode = str(policy.get("mode", "24x7"))
    calendar = policy.get("calendar")
    warning_pct = float(policy.get("warning_pct", 50.0))
    critical_pct = float(policy.get("critical_pct", 80.0))
    default_target = float(policy.get("default_target_minutes", 240.0))

    results: list[dict[str, Any]] = []
    by_sev: dict[str, dict[str, int]] = {}
    for tk in tickets:
        sev = str(tk.get("severity", "p3"))
        tgt = float(targets.get(sev, default_target))
        ev = evaluate_ticket_sla(
            tk, tgt, now_iso, mode=mode, calendar=calendar,
            warning_pct=warning_pct, critical_pct=critical_pct,
        )
        results.append(ev)
        bucket = by_sev.setdefault(sev, {"total": 0, "breached": 0, "compliant": 0})
        bucket["total"] += 1
        if ev["breached"]:
            bucket["breached"] += 1
        else:
            bucket["compliant"] += 1

    total = len(results)
    breached_count = sum(1 for r in results if r["breached"])
    compliance_rate = ((total - breached_count) / total) if total > 0 else 1.0
    triage_queue = sorted(
        [r for r in results if not r["resolved"]],
        key=lambda r: r["remaining_minutes"],
    )
    return {
        "total_tickets": total,
        "breached_count": breached_count,
        "compliant_count": total - breached_count,
        "compliance_rate": round(compliance_rate, 4),
        "by_severity": by_sev,
        "triage_queue": triage_queue,
        "results": results,
    }


def audit_sla_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit an SLA and escalation policy for gaps and misconfigurations."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")

    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "code": code, "message": message})

    targets = policy.get("targets_minutes", {})
    if not isinstance(targets, dict) or not targets:
        add("high", "missing_targets", "policy.targets_minutes must define severity targets.")
    else:
        for sev in ("p1", "p2", "p3"):
            if sev not in targets:
                add("medium", f"missing_{sev}_target", f"Severity '{sev}' has no explicit SLA target.")
        if "p1" in targets and "p2" in targets and float(targets["p1"]) >= float(targets["p2"]):
            add("high", "non_monotonic_p1_p2", "p1 target should be strictly shorter than p2 target.")
        if "p2" in targets and "p3" in targets and float(targets["p2"]) >= float(targets["p3"]):
            add("medium", "non_monotonic_p2_p3", "p2 target should be strictly shorter than p3 target.")

    warning_pct = float(policy.get("warning_pct", 50.0))
    critical_pct = float(policy.get("critical_pct", 80.0))
    if warning_pct >= critical_pct:
        add("high", "invalid_thresholds", "warning_pct must be strictly lower than critical_pct.")

    tiers = policy.get("escalation_tiers")
    if not isinstance(tiers, list) or not tiers:
        add("medium", "missing_escalation_tiers", "Define escalation_tiers so breaches route to owners.")
    else:
        for t in tiers:
            if not t.get("notify"):
                add("low", "empty_tier_notify", f"Escalation tier '{t.get('level')}' has no notify targets.")

    mode = str(policy.get("mode", "24x7"))
    if mode not in _VALID_MODES:
        add("high", "invalid_mode", f"mode must be one of {_VALID_MODES}.")
    if mode == "business_hours" and "calendar" not in policy:
        add("low", "default_business_calendar", "Specify calendar explicitly when using business_hours mode.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "verdict": verdict,
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "compute_sla_deadline":
            result = compute_sla_deadline(
                start_iso=str(args["start_iso"]),
                target_minutes=float(args["target_minutes"]),
                mode=str(args.get("mode", "24x7")),
                calendar=args.get("calendar"),
            )
        elif tool_name == "evaluate_ticket_sla":
            result = evaluate_ticket_sla(
                ticket=args["ticket"],
                target_minutes=float(args["target_minutes"]),
                now_iso=str(args["now_iso"]),
                mode=str(args.get("mode", "24x7")),
                calendar=args.get("calendar"),
                warning_pct=float(args.get("warning_pct", 50.0)),
                critical_pct=float(args.get("critical_pct", 80.0)),
            )
        elif tool_name == "route_escalations":
            result = route_escalations(
                ticket=args["ticket"],
                target_minutes=float(args["target_minutes"]),
                now_iso=str(args["now_iso"]),
                escalation_tiers=args.get("escalation_tiers"),
                mode=str(args.get("mode", "24x7")),
                calendar=args.get("calendar"),
            )
        elif tool_name == "simulate_backlog_compliance":
            result = simulate_backlog_compliance(
                tickets=args["tickets"],
                policy=args["policy"],
                now_iso=str(args["now_iso"]),
            )
        elif tool_name == "audit_sla_policy":
            result = audit_sla_policy(args["policy"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SLA timer and escalation engine")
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
