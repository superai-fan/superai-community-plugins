"""Pure-stdlib notification frequency-cap and quiet-hour planner."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-email-cadence-cap"

DEFAULT_POLICY: dict[str, Any] = {
    "daily_cap": 2,
    "weekly_cap": 6,
    "min_cooldown_hours": 4,
    "quiet_start_local": 22,
    "quiet_end_local": 8,
    "exempt_categories": ["security", "transactional"],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_send_eligibility",
        "description": "Evaluate candidate notifications against opt-outs, frequency caps, cooldowns, and quiet hours.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidates": {"type": "array", "items": {"type": "object"}},
                "history": {"type": "array", "items": {"type": "object"}},
                "suppressed": {"type": "array", "items": {"type": "string"}},
                "policy": {"type": "object"},
            },
            "required": ["candidates"],
        },
    },
    {
        "name": "plan_send_schedule",
        "description": "Assign valid UTC send hours by shifting deferred messages past recipient quiet hours.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidates": {"type": "array", "items": {"type": "object"}},
                "history": {"type": "array", "items": {"type": "object"}},
                "suppressed": {"type": "array", "items": {"type": "string"}},
                "policy": {"type": "object"},
            },
            "required": ["candidates"],
        },
    },
    {
        "name": "audit_recipient_fatigue",
        "description": "Compute fatigue scores and risk tiers from recent recipient notification history.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "history": {"type": "array", "items": {"type": "object"}},
                "policy": {"type": "object"},
            },
            "required": ["history"],
        },
    },
    {
        "name": "optimize_quiet_hours",
        "description": "Score UTC send hours across a timezone-diverse recipient cohort to minimize quiet-hour hits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "recipients": {"type": "array", "items": {"type": "object"}},
                "quiet_start_local": {"type": "integer"},
                "quiet_end_local": {"type": "integer"},
                "preferred_local_hours": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["recipients"],
        },
    },
    {
        "name": "render_cadence_markdown",
        "description": "Render a concise Markdown summary of send eligibility and recipient fatigue.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "candidates": {"type": "array", "items": {"type": "object"}},
                "history": {"type": "array", "items": {"type": "object"}},
                "suppressed": {"type": "array", "items": {"type": "string"}},
                "policy": {"type": "object"},
                "title": {"type": "string"},
            },
            "required": ["candidates"],
        },
    },
]


def _merge_policy(policy: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(DEFAULT_POLICY)
    if policy is not None:
        if not isinstance(policy, dict):
            raise ValueError("policy must be an object")
        merged.update(policy)
    if int(merged["daily_cap"]) < 0 or int(merged["weekly_cap"]) < 0:
        raise ValueError("Frequency caps cannot be negative")
    return merged


def _local_hour(hour_utc: int, tz_offset: int) -> int:
    return (int(hour_utc) + int(tz_offset)) % 24


def _is_quiet(local_hr: int, quiet_start: int, quiet_end: int) -> bool:
    qs, qe = quiet_start % 24, quiet_end % 24
    if qs == qe:
        return False
    if qs < qe:
        return qs <= local_hr < qe
    return local_hr >= qs or local_hr < qe


def _next_allowed_utc(hour_utc: int, tz_offset: int, quiet_start: int, quiet_end: int) -> int:
    for delta in range(24):
        cand = (int(hour_utc) + delta) % 24
        if not _is_quiet(_local_hour(cand, tz_offset), quiet_start, quiet_end):
            return cand
    return int(hour_utc) % 24


def _group_history(history: list[dict[str, Any]] | None) -> dict[str, list[dict[str, Any]]]:
    by_user: dict[str, list[dict[str, Any]]] = {}
    for row in history or []:
        rec = str(row.get("recipient", "")).strip().lower()
        if not rec:
            continue
        by_user.setdefault(rec, []).append({
            "hours_ago": float(row.get("hours_ago", 0.0)),
            "channel": str(row.get("channel", "email")).strip().lower(),
            "category": str(row.get("category", "digest")).strip().lower(),
        })
    return by_user


def evaluate_send_eligibility(
    candidates: list[dict[str, Any]],
    history: list[dict[str, Any]] | None = None,
    suppressed: list[str] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Check candidate sends against opt-out suppressions, caps, cooldowns, and quiet hours."""
    if not isinstance(candidates, list):
        raise ValueError("candidates must be a list")
    pol = _merge_policy(policy)
    exempt = {str(c).strip().lower() for c in pol.get("exempt_categories", [])}
    sup_set = {str(s).strip().lower() for s in (suppressed or []) if str(s).strip()}
    hist_map = _group_history(history)
    daily_cap = int(pol["daily_cap"])
    weekly_cap = int(pol["weekly_cap"])
    min_cool = float(pol["min_cooldown_hours"])
    qs = int(pol["quiet_start_local"])
    qe = int(pol["quiet_end_local"])

    decisions: list[dict[str, Any]] = []
    counts = {"send": 0, "defer": 0, "suppress": 0}

    for idx, cand in enumerate(candidates):
        if not isinstance(cand, dict):
            raise ValueError(f"candidates[{idx}] must be an object")
        rec = str(cand.get("recipient", "")).strip().lower()
        if not rec:
            raise ValueError(f"candidates[{idx}] requires non-empty 'recipient'")
        cat = str(cand.get("category", "digest")).strip().lower()
        hour_utc = int(cand.get("hour_utc", 12)) % 24
        tz = int(cand.get("tz_offset", 0))
        local_hr = _local_hour(hour_utc, tz)
        rows = hist_map.get(rec, [])
        sent_24h = sum(1 for r in rows if r["hours_ago"] < 24.0)
        sent_7d = sum(1 for r in rows if r["hours_ago"] < 168.0)
        most_recent = min((r["hours_ago"] for r in rows), default=9999.0)

        reasons: list[str] = []
        if cat in exempt:
            verdict = "send"
            reasons.append("exempt_category")
        elif rec in sup_set or bool(cand.get("opted_out", False)):
            verdict = "suppress"
            reasons.append("opted_out_or_suppressed")
        elif sent_24h >= daily_cap:
            verdict = "suppress"
            reasons.append(f"daily_cap_{sent_24h}/{daily_cap}")
        elif sent_7d >= weekly_cap:
            verdict = "suppress"
            reasons.append(f"weekly_cap_{sent_7d}/{weekly_cap}")
        else:
            if most_recent < min_cool:
                reasons.append(f"cooldown_{round(most_recent, 1)}h<{min_cool}h")
            if _is_quiet(local_hr, qs, qe):
                reasons.append(f"quiet_hour_local_{local_hr:02d}h")
            verdict = "defer" if reasons else "send"
            if verdict == "send":
                reasons.append("eligible")

        counts[verdict] += 1
        decisions.append({
            "recipient": rec,
            "category": cat,
            "requested_hour_utc": hour_utc,
            "local_hour": local_hr,
            "verdict": verdict,
            "reasons": reasons,
        })

    return {"counts": counts, "decisions": decisions}


def plan_send_schedule(
    candidates: list[dict[str, Any]],
    history: list[dict[str, Any]] | None = None,
    suppressed: list[str] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assign permitted UTC send hours for sendable and quiet-hour-deferred items."""
    pol = _merge_policy(policy)
    qs, qe = int(pol["quiet_start_local"]), int(pol["quiet_end_local"])
    eval_res = evaluate_send_eligibility(candidates, history=history, suppressed=suppressed, policy=pol)

    scheduled: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for cand, dec in zip(candidates, eval_res["decisions"]):
        if dec["verdict"] == "suppress":
            skipped.append({"recipient": dec["recipient"], "reasons": dec["reasons"]})
            continue
        tz = int(cand.get("tz_offset", 0))
        req_hr = dec["requested_hour_utc"]
        if dec["verdict"] == "send":
            assigned_hr = req_hr
            shifted = 0
        else:
            assigned_hr = _next_allowed_utc(req_hr, tz, qs, qe)
            shifted = (assigned_hr - req_hr) % 24
        scheduled.append({
            "recipient": dec["recipient"],
            "category": dec["category"],
            "requested_hour_utc": req_hr,
            "scheduled_hour_utc": assigned_hr,
            "shift_hours": shifted,
            "local_hour": _local_hour(assigned_hr, tz),
        })

    return {
        "scheduled_count": len(scheduled),
        "skipped_count": len(skipped),
        "scheduled": scheduled,
        "skipped": skipped,
    }


def audit_recipient_fatigue(
    history: list[dict[str, Any]],
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute recipient fatigue scores (0-100) and risk tiers from recent sends."""
    pol = _merge_policy(policy)
    hist_map = _group_history(history)
    daily_cap = max(1, int(pol["daily_cap"]))
    weekly_cap = max(1, int(pol["weekly_cap"]))

    reports: list[dict[str, Any]] = []
    high_risk = 0
    for rec in sorted(hist_map):
        rows = hist_map[rec]
        s24 = sum(1 for r in rows if r["hours_ago"] < 24.0)
        s7d = sum(1 for r in rows if r["hours_ago"] < 168.0)
        channels = len({r["channel"] for r in rows if r["hours_ago"] < 168.0})
        score = round(min(100.0, (s24 / daily_cap) * 45.0 + (s7d / weekly_cap) * 40.0 + max(0, channels - 1) * 7.5), 1)
        tier = "high" if score >= 75.0 else ("medium" if score >= 45.0 else "low")
        if tier == "high":
            high_risk += 1
        reports.append({
            "recipient": rec,
            "sent_24h": s24,
            "sent_7d": s7d,
            "distinct_channels_7d": channels,
            "fatigue_score": score,
            "risk_tier": tier,
        })

    return {
        "recipient_count": len(reports),
        "high_risk_count": high_risk,
        "recipients": reports,
    }


def optimize_quiet_hours(
    recipients: list[dict[str, Any]],
    quiet_start_local: int = 22,
    quiet_end_local: int = 8,
    preferred_local_hours: list[int] | None = None,
) -> dict[str, Any]:
    """Rank UTC send hours to maximize active, non-quiet recipient reach."""
    if not isinstance(recipients, list) or not recipients:
        raise ValueError("recipients must be a non-empty list")
    pref = set(int(h) % 24 for h in (preferred_local_hours or [9, 10, 11, 14, 15, 16]))

    hourly_scores: list[dict[str, Any]] = []
    for utc_hr in range(24):
        awake = 0
        preferred = 0
        for rec in recipients:
            tz = int(rec.get("tz_offset", 0))
            lh = _local_hour(utc_hr, tz)
            if not _is_quiet(lh, quiet_start_local, quiet_end_local):
                awake += 1
                if lh in pref:
                    preferred += 1
        score = round((awake / len(recipients)) * 70.0 + (preferred / len(recipients)) * 30.0, 2)
        hourly_scores.append({
            "hour_utc": utc_hr,
            "reachable_count": awake,
            "preferred_count": preferred,
            "reach_pct": round((awake / len(recipients)) * 100.0, 1),
            "score": score,
        })

    ranked = sorted(hourly_scores, key=lambda x: (-x["score"], x["hour_utc"]))
    return {
        "recipient_count": len(recipients),
        "best_hour_utc": ranked[0]["hour_utc"],
        "top_hours": ranked[:5],
    }


def render_cadence_markdown(
    candidates: list[dict[str, Any]],
    history: list[dict[str, Any]] | None = None,
    suppressed: list[str] | None = None,
    policy: dict[str, Any] | None = None,
    title: str = "Notification Cadence Report",
) -> dict[str, Any]:
    """Render a concise Markdown report covering eligibility decisions and fatigue."""
    elig = evaluate_send_eligibility(candidates, history=history, suppressed=suppressed, policy=policy)
    fat = audit_recipient_fatigue(history or [], policy=policy)
    c = elig["counts"]
    lines = [
        f"# {title}",
        "",
        f"- Send: {c['send']} | Defer: {c['defer']} | Suppress: {c['suppress']} | High-Fatigue Recipients: {fat['high_risk_count']}",
        "",
        "## Eligibility",
        "| Recipient | Category | Local Hour | Verdict | Reasons |",
        "| --- | --- | ---: | --- | --- |",
    ]
    for d in elig["decisions"]:
        lines.append(
            f"| {d['recipient']} | {d['category']} | {d['local_hour']:02d}:00 | {d['verdict']} | {', '.join(d['reasons'])} |"
        )
    return {"format": "markdown", "content": "\n".join(lines), "candidate_count": len(candidates)}


_HANDLERS = {
    "evaluate_send_eligibility": evaluate_send_eligibility,
    "plan_send_schedule": plan_send_schedule,
    "audit_recipient_fatigue": audit_recipient_fatigue,
    "optimize_quiet_hours": optimize_quiet_hours,
    "render_cadence_markdown": render_cadence_markdown,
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
    parser = argparse.ArgumentParser(description="Email frequency-cap and quiet-hour planner")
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
