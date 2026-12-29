"""Pure-stdlib conversation SLA countdown, business-hour elapsed time, and team scorecard tracker."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from typing import Any

PLUGIN_ID = "superai-thread-sla-tracker"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_elapsed_minutes",
        "description": "Calculate elapsed 24x7 or business-hour minutes between two ISO timestamps minus optional pause windows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start": {"type": "string"},
                "end": {"type": "string"},
                "business_hours": {"type": "object"},
                "pauses": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["start", "end"],
        },
    },
    {
        "name": "evaluate_thread_sla",
        "description": "Evaluate first-response, next-reply, and resolution SLA status and countdowns for one thread.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "thread": {"type": "object"},
                "now": {"type": "string"},
                "policy": {"type": "object"},
                "business_hours": {"type": "object"},
                "warn_ratio": {"type": "number"},
            },
            "required": ["thread", "now", "policy"],
        },
    },
    {
        "name": "flag_at_risk_threads",
        "description": "Scan a list of threads and rank breached and at-risk threads by urgency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "threads": {"type": "array", "items": {"type": "object"}},
                "now": {"type": "string"},
                "policy": {"type": "object"},
                "business_hours": {"type": "object"},
                "warn_ratio": {"type": "number"},
            },
            "required": ["threads", "now", "policy"],
        },
    },
    {
        "name": "compute_team_sla_scorecard",
        "description": "Aggregate team SLA compliance rates, breach counts, and mean response/resolution times.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "threads": {"type": "array", "items": {"type": "object"}},
                "now": {"type": "string"},
                "policy": {"type": "object"},
                "business_hours": {"type": "object"},
                "warn_ratio": {"type": "number"},
            },
            "required": ["threads", "now", "policy"],
        },
    },
    {
        "name": "render_sla_report",
        "description": "Render a team SLA scorecard or at-risk queue as Markdown or JSON.",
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


def _parse_dt(value: Any) -> dt.datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a non-empty ISO string")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO timestamp: '{value}'") from exc
    return parsed.astimezone(dt.timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)


def _overlap_minutes(
    a_start: dt.datetime,
    a_end: dt.datetime,
    b_start: dt.datetime,
    b_end: dt.datetime,
) -> float:
    lo = max(a_start, b_start)
    hi = min(a_end, b_end)
    if hi <= lo:
        return 0.0
    return (hi - lo).total_seconds() / 60.0


def _raw_business_minutes(
    start: dt.datetime,
    end: dt.datetime,
    business_hours: dict[str, Any] | None,
) -> float:
    if end <= start:
        return 0.0
    if not business_hours:
        return (end - start).total_seconds() / 60.0

    start_hour = int(business_hours.get("start_hour", 9))
    end_hour = int(business_hours.get("end_hour", 17))
    workdays = set(int(d) for d in business_hours.get("workdays", [0, 1, 2, 3, 4]))
    holidays = {str(h).strip() for h in business_hours.get("holidays", [])}
    if not (0 <= start_hour < end_hour <= 24):
        raise ValueError("business_hours requires 0 <= start_hour < end_hour <= 24")

    total = 0.0
    cur_date = start.date()
    end_date = end.date()
    while cur_date <= end_date:
        if cur_date.weekday() in workdays and cur_date.isoformat() not in holidays:
            win_start = dt.datetime(cur_date.year, cur_date.month, cur_date.day, start_hour, 0, tzinfo=dt.timezone.utc)
            if end_hour == 24:
                next_d = cur_date + dt.timedelta(days=1)
                win_end = dt.datetime(next_d.year, next_d.month, next_d.day, 0, 0, tzinfo=dt.timezone.utc)
            else:
                win_end = dt.datetime(cur_date.year, cur_date.month, cur_date.day, end_hour, 0, tzinfo=dt.timezone.utc)
            total += _overlap_minutes(start, end, win_start, win_end)
        cur_date += dt.timedelta(days=1)
    return total


def calc_elapsed_minutes(
    start: str,
    end: str,
    business_hours: dict[str, Any] | None = None,
    pauses: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Compute elapsed 24x7 or business-hour minutes minus overlapping pause intervals."""
    s_dt = _parse_dt(start)
    e_dt = _parse_dt(end)
    if e_dt < s_dt:
        raise ValueError("end timestamp cannot precede start timestamp")
    gross = _raw_business_minutes(s_dt, e_dt, business_hours)
    paused = 0.0
    for p in pauses or []:
        if not isinstance(p, dict) or not p.get("start") or not p.get("end"):
            continue
        ps = max(s_dt, _parse_dt(p["start"]))
        pe = min(e_dt, _parse_dt(p["end"]))
        if pe > ps:
            paused += _raw_business_minutes(ps, pe, business_hours)
    net = max(0.0, gross - paused)
    return {
        "mode": "business_hours" if business_hours else "24x7",
        "gross_minutes": round(gross, 2),
        "paused_minutes": round(paused, 2),
        "elapsed_minutes": round(net, 2),
    }


def _judge_metric(elapsed: float, target: float, completed: bool, warn_ratio: float) -> dict[str, Any]:
    remaining = round(target - elapsed, 2)
    if completed:
        status = "met" if elapsed <= target else "breached"
    elif elapsed > target:
        status = "breached"
    elif elapsed >= target * warn_ratio:
        status = "at_risk"
    else:
        status = "ok"
    return {
        "elapsed_min": round(elapsed, 2),
        "target_min": round(target, 2),
        "remaining_min": remaining,
        "completed": completed,
        "status": status,
    }


def evaluate_thread_sla(
    thread: dict[str, Any],
    now: str,
    policy: dict[str, Any],
    business_hours: dict[str, Any] | None = None,
    warn_ratio: float = 0.8,
) -> dict[str, Any]:
    """Evaluate first-response, next-reply, and resolution SLA status for one thread."""
    if not isinstance(thread, dict) or not isinstance(policy, dict):
        raise ValueError("thread and policy must be objects")
    if not (0.1 <= warn_ratio < 1.0):
        raise ValueError("warn_ratio must be in [0.1, 1.0)")
    tid = str(thread.get("id", "T-001"))
    created_at = str(thread["created_at"])
    pauses = thread.get("pauses", [])
    metrics: dict[str, dict[str, Any]] = {}

    if "first_response_min" in policy:
        end_ref = str(thread["first_reply_at"]) if thread.get("first_reply_at") else now
        elapsed = calc_elapsed_minutes(created_at, end_ref, business_hours, pauses)["elapsed_minutes"]
        metrics["first_response"] = _judge_metric(elapsed, float(policy["first_response_min"]), bool(thread.get("first_reply_at")), warn_ratio)

    if "next_reply_min" in policy and thread.get("last_customer_at"):
        end_ref = str(thread["last_agent_reply_at"]) if (thread.get("last_agent_reply_at") and _parse_dt(thread["last_agent_reply_at"]) >= _parse_dt(thread["last_customer_at"])) else now
        done = bool(thread.get("last_agent_reply_at") and _parse_dt(thread["last_agent_reply_at"]) >= _parse_dt(thread["last_customer_at"]))
        elapsed = calc_elapsed_minutes(str(thread["last_customer_at"]), end_ref, business_hours, pauses)["elapsed_minutes"]
        metrics["next_reply"] = _judge_metric(elapsed, float(policy["next_reply_min"]), done, warn_ratio)

    if "resolution_min" in policy:
        end_ref = str(thread["resolved_at"]) if thread.get("resolved_at") else now
        elapsed = calc_elapsed_minutes(created_at, end_ref, business_hours, pauses)["elapsed_minutes"]
        metrics["resolution"] = _judge_metric(elapsed, float(policy["resolution_min"]), bool(thread.get("resolved_at")), warn_ratio)

    statuses = [m["status"] for m in metrics.values()]
    if "breached" in statuses:
        overall = "breached"
    elif "at_risk" in statuses:
        overall = "at_risk"
    elif statuses and all(s == "met" for s in statuses):
        overall = "met"
    else:
        overall = "ok"

    min_rem = min((m["remaining_min"] for m in metrics.values() if not m["completed"]), default=0.0)
    return {
        "thread_id": tid,
        "overall_status": overall,
        "min_remaining_min": round(min_rem, 2),
        "metrics": metrics,
    }


def flag_at_risk_threads(
    threads: list[dict[str, Any]],
    now: str,
    policy: dict[str, Any],
    business_hours: dict[str, Any] | None = None,
    warn_ratio: float = 0.8,
) -> dict[str, Any]:
    """Return breached and at-risk threads ranked by tightest countdown."""
    if not isinstance(threads, list) or not threads:
        raise ValueError("threads must be a non-empty list of objects")
    flagged: list[dict[str, Any]] = []
    for th in threads:
        ev = evaluate_thread_sla(th, now, policy, business_hours=business_hours, warn_ratio=warn_ratio)
        if ev["overall_status"] in ("breached", "at_risk"):
            flagged.append(ev)
    order = {"breached": 0, "at_risk": 1}
    flagged.sort(key=lambda r: (order[r["overall_status"]], r["min_remaining_min"], r["thread_id"]))
    return {
        "total_threads": len(threads),
        "flagged_count": len(flagged),
        "breached_count": sum(1 for f in flagged if f["overall_status"] == "breached"),
        "at_risk_count": sum(1 for f in flagged if f["overall_status"] == "at_risk"),
        "threads": flagged,
    }


def compute_team_sla_scorecard(
    threads: list[dict[str, Any]],
    now: str,
    policy: dict[str, Any],
    business_hours: dict[str, Any] | None = None,
    warn_ratio: float = 0.8,
) -> dict[str, Any]:
    """Aggregate team SLA compliance rates and average elapsed times across threads."""
    if not isinstance(threads, list) or not threads:
        raise ValueError("threads must be a non-empty list of objects")
    evals = [evaluate_thread_sla(th, now, policy, business_hours=business_hours, warn_ratio=warn_ratio) for th in threads]
    status_counts = {s: sum(1 for e in evals if e["overall_status"] == s) for s in ("met", "ok", "at_risk", "breached")}
    compliant = status_counts["met"] + status_counts["ok"] + status_counts["at_risk"]
    compliance_pct = round((compliant / len(evals)) * 100.0, 1)

    frt_vals = [e["metrics"]["first_response"]["elapsed_min"] for e in evals if "first_response" in e["metrics"]]
    res_vals = [e["metrics"]["resolution"]["elapsed_min"] for e in evals if "resolution" in e["metrics"]]
    return {
        "thread_count": len(evals),
        "compliance_pct": compliance_pct,
        "status_counts": status_counts,
        "avg_first_response_min": round(sum(frt_vals) / len(frt_vals), 2) if frt_vals else 0.0,
        "avg_resolution_min": round(sum(res_vals) / len(res_vals), 2) if res_vals else 0.0,
        "evaluations": evals,
    }


def render_sla_report(
    payload: dict[str, Any],
    fmt: str = "markdown",
    title: str = "Thread SLA Report",
) -> dict[str, Any]:
    """Render a team scorecard or at-risk queue as Markdown or JSON."""
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    if fmt not in ("markdown", "json"):
        raise ValueError("fmt must be 'markdown' or 'json'")
    if fmt == "json":
        return {"format": "json", "rendered": json.dumps({"title": title, **payload}, ensure_ascii=False, indent=2)}

    lines = [f"# {title}", ""]
    if "compliance_pct" in payload:
        sc = payload.get("status_counts", {})
        lines.extend([
            f"- **Compliance**: **{payload['compliance_pct']}%** | **Threads**: {payload.get('thread_count', 0)}",
            f"- **Met**: {sc.get('met', 0)} | **OK**: {sc.get('ok', 0)} | **At Risk**: {sc.get('at_risk', 0)} | **Breached**: {sc.get('breached', 0)}",
            f"- **Avg First Response**: {payload.get('avg_first_response_min', 0)}m | **Avg Resolution**: {payload.get('avg_resolution_min', 0)}m",
        ])
    else:
        lines.append(f"- **Flagged**: {payload.get('flagged_count', 0)} (breached: {payload.get('breached_count', 0)}, at_risk: {payload.get('at_risk_count', 0)})")
        lines.append("")
        for t in payload.get("threads", []):
            lines.append(f"- **{t['thread_id']}** [{t['overall_status']}] (remaining: {t['min_remaining_min']}m)")
    return {"format": "markdown", "rendered": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": "args must be an object"}
    try:
        if name == "calc_elapsed_minutes":
            result = calc_elapsed_minutes(
                payload["start"],
                payload["end"],
                payload.get("business_hours"),
                payload.get("pauses"),
            )
        elif name == "evaluate_thread_sla":
            result = evaluate_thread_sla(
                payload["thread"],
                payload["now"],
                payload["policy"],
                payload.get("business_hours"),
                float(payload.get("warn_ratio", 0.8)),
            )
        elif name == "flag_at_risk_threads":
            result = flag_at_risk_threads(
                payload["threads"],
                payload["now"],
                payload["policy"],
                payload.get("business_hours"),
                float(payload.get("warn_ratio", 0.8)),
            )
        elif name == "compute_team_sla_scorecard":
            result = compute_team_sla_scorecard(
                payload["threads"],
                payload["now"],
                payload["policy"],
                payload.get("business_hours"),
                float(payload.get("warn_ratio", 0.8)),
            )
        elif name == "render_sla_report":
            result = render_sla_report(
                payload["payload"],
                str(payload.get("fmt", "markdown")),
                str(payload.get("title", "Thread SLA Report")),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Conversation SLA countdown and breach tracker")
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
