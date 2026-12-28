"""Offline PAM break-glass and JIT elevation auditor plugin."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-pam-priv-auditor"

TICKET_RE = re.compile(r"^[A-Z]{2,8}-\d{1,8}$")

TOOL_SPEC = [
    {
        "name": "audit_standing_admins",
        "description": "Flag permanent, shared, stale, or non-MFA privileged accounts.",
        "input_schema": {
            "type": "object",
            "properties": {
                "accounts": {"type": "array", "items": {"type": "object"}},
                "max_inactive_days": {"type": "integer"},
            },
            "required": ["accounts"],
        },
    },
    {
        "name": "audit_jit_elevations",
        "description": "Validate JIT elevation requests for tickets, TTL caps, and separation of duties.",
        "input_schema": {
            "type": "object",
            "properties": {
                "elevations": {"type": "array", "items": {"type": "object"}},
                "max_ttl_minutes": {"type": "integer"},
            },
            "required": ["elevations"],
        },
    },
    {
        "name": "audit_break_glass",
        "description": "Audit emergency break-glass sessions for dual custody, recording, and post-review.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sessions": {"type": "array", "items": {"type": "object"}},
                "max_duration_minutes": {"type": "integer"},
            },
            "required": ["sessions"],
        },
    },
    {
        "name": "detect_approval_anomalies",
        "description": "Detect self-approval, high approver concentration, and off-hours elevation bursts.",
        "input_schema": {
            "type": "object",
            "properties": {
                "elevations": {"type": "array", "items": {"type": "object"}},
                "business_hours_utc": {"type": "array", "items": {"type": "integer"}},
                "concentration_threshold": {"type": "number"},
            },
            "required": ["elevations"],
        },
    },
    {
        "name": "score_pam_posture",
        "description": "Compute a composite 0-100 PAM governance score across accounts, JIT, and break-glass logs.",
        "input_schema": {
            "type": "object",
            "properties": {
                "accounts": {"type": "array", "items": {"type": "object"}},
                "elevations": {"type": "array", "items": {"type": "object"}},
                "sessions": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _parse_iso(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def audit_standing_admins(args: dict[str, Any]) -> dict[str, Any]:
    accounts = args.get("accounts")
    if not isinstance(accounts, list):
        raise ValueError("'accounts' must be a list of objects.")
    max_inactive = int(args.get("max_inactive_days", 90))

    findings: list[dict[str, Any]] = []
    standing_count = 0
    for idx, acc in enumerate(accounts):
        if not isinstance(acc, dict):
            continue
        aid = str(acc.get("id") or f"acct-{idx + 1}")
        if acc.get("standing", False):
            standing_count += 1
            findings.append({"account_id": aid, "code": "STANDING_ADMIN", "severity": "high", "message": "Permanent standing admin privilege should convert to JIT."})
        if acc.get("shared", False):
            findings.append({"account_id": aid, "code": "SHARED_ACCOUNT", "severity": "critical", "message": "Shared privileged account breaks individual attribution."})
        if acc.get("mfa", True) is False:
            findings.append({"account_id": aid, "code": "MISSING_MFA", "severity": "critical", "message": "Privileged account lacks MFA enforcement."})
        inactive_days = acc.get("days_since_login")
        if isinstance(inactive_days, (int, float)) and inactive_days > max_inactive:
            findings.append({"account_id": aid, "code": "STALE_ADMIN", "severity": "medium", "message": f"Inactive for {inactive_days} days (> {max_inactive})."})

    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "account_count": len(accounts),
        "standing_admin_count": standing_count,
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def audit_jit_elevations(args: dict[str, Any]) -> dict[str, Any]:
    elevations = args.get("elevations")
    if not isinstance(elevations, list):
        raise ValueError("'elevations' must be a list of objects.")
    max_ttl = int(args.get("max_ttl_minutes", 120))

    findings: list[dict[str, Any]] = []
    for idx, ev in enumerate(elevations):
        if not isinstance(ev, dict):
            continue
        eid = str(ev.get("id") or f"elev-{idx + 1}")
        req = str(ev.get("requester") or "").strip().lower()
        app = str(ev.get("approver") or "").strip().lower()
        ticket = str(ev.get("ticket") or "").strip()
        ttl = ev.get("ttl_minutes")

        if not app:
            findings.append({"elevation_id": eid, "code": "MISSING_APPROVER", "severity": "high", "message": "Elevation lacks recorded approver."})
        elif req and req == app:
            findings.append({"elevation_id": eid, "code": "SELF_APPROVAL", "severity": "critical", "message": "Requester self-approved privileged elevation."})
        if not ticket or not TICKET_RE.match(ticket):
            findings.append({"elevation_id": eid, "code": "INVALID_OR_MISSING_TICKET", "severity": "medium", "message": f"Ticket '{ticket}' missing or malformed."})
        if not isinstance(ttl, (int, float)) or ttl <= 0:
            findings.append({"elevation_id": eid, "code": "UNBOUNDED_TTL", "severity": "high", "message": "Elevation missing positive TTL bound."})
        elif ttl > max_ttl:
            findings.append({"elevation_id": eid, "code": "EXCESSIVE_TTL", "severity": "high", "message": f"TTL {ttl}m exceeds policy cap {max_ttl}m."})

    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "elevation_count": len(elevations),
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def audit_break_glass(args: dict[str, Any]) -> dict[str, Any]:
    sessions = args.get("sessions")
    if not isinstance(sessions, list):
        raise ValueError("'sessions' must be a list of objects.")
    max_dur = int(args.get("max_duration_minutes", 60))

    findings: list[dict[str, Any]] = []
    for idx, sess in enumerate(sessions):
        if not isinstance(sess, dict):
            continue
        sid = str(sess.get("id") or f"bg-{idx + 1}")
        approvers = [str(a).strip().lower() for a in (sess.get("approvers") or []) if str(a).strip()]
        unique_approvers = set(approvers)
        if len(unique_approvers) < 2:
            findings.append({"session_id": sid, "code": "DUAL_CUSTODY_GAP", "severity": "critical", "message": f"Break-glass requires 2 distinct approvers; found {len(unique_approvers)}."})
        if not sess.get("session_recorded", False):
            findings.append({"session_id": sid, "code": "UNRECORDED_SESSION", "severity": "high", "message": "Break-glass session lacks audit recording."})
        if not sess.get("alert_sent", False):
            findings.append({"session_id": sid, "code": "NO_ALERT_TRIGGERED", "severity": "high", "message": "Break-glass activation did not emit real-time alert."})
        if not sess.get("post_incident_review", False):
            findings.append({"session_id": sid, "code": "MISSING_POST_REVIEW", "severity": "medium", "message": "Post-incident review not completed."})
        dur = sess.get("duration_minutes")
        if isinstance(dur, (int, float)) and dur > max_dur:
            findings.append({"session_id": sid, "code": "BREAK_GLASS_OVERLONG", "severity": "high", "message": f"Duration {dur}m exceeds cap {max_dur}m."})

    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "session_count": len(sessions),
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def detect_approval_anomalies(args: dict[str, Any]) -> dict[str, Any]:
    elevations = args.get("elevations")
    if not isinstance(elevations, list):
        raise ValueError("'elevations' must be a list of objects.")
    hours = args.get("business_hours_utc") or [8, 18]
    start_h, end_h = int(hours[0]), int(hours[1])
    conc_thresh = float(args.get("concentration_threshold", 0.6))

    approver_counts: Counter[str] = Counter()
    off_hours: list[str] = []
    pair_counts: Counter[tuple[str, str]] = Counter()
    self_approvals: list[str] = []

    for idx, ev in enumerate(elevations):
        if not isinstance(ev, dict):
            continue
        eid = str(ev.get("id") or f"elev-{idx + 1}")
        req = str(ev.get("requester") or "").strip().lower()
        app = str(ev.get("approver") or "").strip().lower()
        if app:
            approver_counts[app] += 1
            pair_counts[(req, app)] += 1
        if req and app and req == app:
            self_approvals.append(eid)
        ts = _parse_iso(ev.get("timestamp"))
        if ts is not None and not (start_h <= ts.hour < end_h):
            off_hours.append(eid)

    total = sum(approver_counts.values())
    concentrated = [
        {"approver": k, "count": v, "share": round(v / total, 4)}
        for k, v in approver_counts.items()
        if total >= 3 and (v / total) >= conc_thresh
    ]
    repeated_pairs = [
        {"requester": r, "approver": a, "count": c}
        for (r, a), c in pair_counts.items()
        if c >= 3 and r != a
    ]
    return {
        "total_elevations": len(elevations),
        "self_approval_ids": self_approvals,
        "off_hours_ids": off_hours,
        "concentrated_approvers": concentrated,
        "repeated_pairs": repeated_pairs,
        "anomaly_detected": bool(self_approvals or concentrated or off_hours),
    }


def score_pam_posture(args: dict[str, Any]) -> dict[str, Any]:
    accounts = args.get("accounts") or []
    elevations = args.get("elevations") or []
    sessions = args.get("sessions") or []

    a_res = audit_standing_admins({"accounts": accounts})
    j_res = audit_jit_elevations({"elevations": elevations})
    b_res = audit_break_glass({"sessions": sessions})

    penalty_map = {"critical": 25, "high": 12, "medium": 5, "low": 2}
    all_findings = a_res["findings"] + j_res["findings"] + b_res["findings"]
    penalty = sum(penalty_map.get(f["severity"], 5) for f in all_findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 65 else "D" if score >= 50 else "F"
    return {
        "score": score,
        "grade": grade,
        "total_findings": len(all_findings),
        "standing_admin_findings": a_res["finding_count"],
        "jit_findings": j_res["finding_count"],
        "break_glass_findings": b_res["finding_count"],
        "compliant": a_res["compliant"] and j_res["compliant"] and b_res["compliant"],
    }


_HANDLERS = {
    "audit_standing_admins": audit_standing_admins,
    "audit_jit_elevations": audit_jit_elevations,
    "audit_break_glass": audit_break_glass,
    "detect_approval_anomalies": detect_approval_anomalies,
    "score_pam_posture": score_pam_posture,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PAM break-glass and JIT elevation auditor CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
