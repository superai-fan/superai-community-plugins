"""Offline GDPR/CCPA Data Subject Request (DSR) SLA workflow tracker."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-gdpr-dsr-tracker"

REGIME_RULES = {
    "gdpr": {"base_days": 30, "max_extension_days": 60},
    "ccpa": {"base_days": 45, "max_extension_days": 45},
    "pipl": {"base_days": 30, "max_extension_days": 30},
}

VALID_TYPES = {"access", "erasure", "portability", "rectification", "opt_out", "restriction"}
RECEIPT_OK_STATUSES = {"deleted", "anonymized", "redacted", "not_present", "exempt_legal_hold"}

TOOL_SPEC = [
    {
        "name": "evaluate_dsr_slas",
        "description": "Calculate statutory deadlines, extension allowances, and SLA breach statuses for DSRs.",
        "input_schema": {
            "type": "object",
            "properties": {
                "requests": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "due_soon_days": {"type": "integer"},
            },
            "required": ["requests"],
        },
    },
    {
        "name": "verify_deletion_receipts",
        "description": "Reconcile expected downstream data systems against submitted erasure receipts.",
        "input_schema": {
            "type": "object",
            "properties": {
                "expected_systems": {"type": "array", "items": {"type": "string"}},
                "receipts": {"type": "array", "items": {"type": "object"}},
                "deadline": {"type": "string"},
            },
            "required": ["expected_systems", "receipts"],
        },
    },
    {
        "name": "validate_extension",
        "description": "Validate whether a DSR deadline extension complies with statutory cap and notice rules.",
        "input_schema": {
            "type": "object",
            "properties": {
                "regime": {"type": "string"},
                "requested_days": {"type": "integer"},
                "subject_notified": {"type": "boolean"},
                "reason": {"type": "string"},
            },
            "required": ["regime", "requested_days"],
        },
    },
    {
        "name": "compute_compliance_scorecard",
        "description": "Compute composite DSR on-time SLA rate, breach count, and receipt completeness score.",
        "input_schema": {
            "type": "object",
            "properties": {
                "requests": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
            },
            "required": ["requests"],
        },
    },
    {
        "name": "generate_dsr_queue_plan",
        "description": "Prioritize open DSR tickets by SLA urgency, breach state, and request type.",
        "input_schema": {
            "type": "object",
            "properties": {
                "requests": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
            },
            "required": ["requests"],
        },
    },
]


def _parse_date(raw: Any) -> date | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def validate_extension(args: dict[str, Any]) -> dict[str, Any]:
    regime = str(args.get("regime") or "").strip().lower()
    if regime not in REGIME_RULES:
        raise ValueError(f"Unknown regime '{regime}'. Expected one of {sorted(REGIME_RULES)}.")
    req_days = int(args.get("requested_days", 0))
    notified = bool(args.get("subject_notified", False))
    reason = str(args.get("reason") or "").strip()
    max_ext = REGIME_RULES[regime]["max_extension_days"]

    issues: list[str] = []
    if req_days <= 0:
        issues.append("requested_days must be positive.")
    elif req_days > max_ext:
        issues.append(f"Requested {req_days}d exceeds {regime.upper()} max extension {max_ext}d.")
    if not notified:
        issues.append("Data subject must be notified within the initial statutory window.")
    if len(reason) < 10:
        issues.append("Extension requires a documented complexity or volume rationale.")

    return {
        "regime": regime,
        "requested_days": req_days,
        "max_extension_days": max_ext,
        "valid": len(issues) == 0,
        "issues": issues,
    }


def evaluate_dsr_slas(args: dict[str, Any]) -> dict[str, Any]:
    requests = args.get("requests")
    if not isinstance(requests, list):
        raise ValueError("'requests' must be a list of objects.")
    as_of = _parse_date(args.get("as_of")) if args.get("as_of") else datetime.now(timezone.utc).date()
    if as_of is None:
        raise ValueError("Invalid 'as_of' ISO date.")
    due_soon_days = max(1, int(args.get("due_soon_days", 5)))

    items: list[dict[str, Any]] = []
    counts = {"on_track": 0, "due_soon": 0, "breached": 0, "completed_on_time": 0, "completed_late": 0}
    for idx, req in enumerate(requests):
        if not isinstance(req, dict):
            continue
        rid = str(req.get("id") or f"DSR-{idx + 1}")
        regime = str(req.get("regime") or "gdpr").strip().lower()
        if regime not in REGIME_RULES:
            raise ValueError(f"Unknown regime '{regime}' on request '{rid}'.")
        rtype = str(req.get("type") or "access").strip().lower()
        rec_date = _parse_date(req.get("received_at"))
        if rec_date is None:
            raise ValueError(f"Request '{rid}' requires valid ISO received_at date.")

        ext_days = int(req.get("extension_days", 0))
        ext_valid = False
        if ext_days > 0:
            ev = validate_extension({
                "regime": regime,
                "requested_days": ext_days,
                "subject_notified": bool(req.get("extension_notified", False)),
                "reason": str(req.get("extension_reason") or ""),
            })
            ext_valid = ev["valid"]
        effective_ext = min(ext_days, REGIME_RULES[regime]["max_extension_days"]) if ext_valid else 0
        deadline = rec_date + timedelta(days=REGIME_RULES[regime]["base_days"] + effective_ext)

        status = str(req.get("status") or "open").strip().lower()
        comp_date = _parse_date(req.get("completed_at"))
        if status in ("closed", "completed", "done") and comp_date is not None:
            duration_days = (comp_date - rec_date).days
            remaining = (deadline - comp_date).days
            sla_state = "completed_on_time" if comp_date <= deadline else "completed_late"
        else:
            duration_days = (as_of - rec_date).days
            remaining = (deadline - as_of).days
            if remaining < 0:
                sla_state = "breached"
            elif remaining <= due_soon_days:
                sla_state = "due_soon"
            else:
                sla_state = "on_track"

        counts[sla_state] += 1
        items.append({
            "id": rid,
            "regime": regime,
            "type": rtype if rtype in VALID_TYPES else "other",
            "received_at": rec_date.isoformat(),
            "deadline": deadline.isoformat(),
            "extension_applied_days": effective_ext,
            "age_or_cycle_days": duration_days,
            "days_remaining": remaining,
            "sla_state": sla_state,
        })

    return {
        "as_of": as_of.isoformat(),
        "total_requests": len(items),
        "counts": counts,
        "items": items,
    }


def verify_deletion_receipts(args: dict[str, Any]) -> dict[str, Any]:
    expected = args.get("expected_systems")
    receipts = args.get("receipts")
    if not isinstance(expected, list) or not isinstance(receipts, list):
        raise ValueError("'expected_systems' and 'receipts' must be lists.")
    exp_set = {str(s).strip().lower() for s in expected if str(s).strip()}
    deadline = _parse_date(args.get("deadline")) if args.get("deadline") else None

    rec_map: dict[str, dict[str, Any]] = {}
    for r in receipts:
        if isinstance(r, dict) and r.get("system"):
            rec_map[str(r["system"]).strip().lower()] = r

    missing: list[str] = []
    failed: list[dict[str, str]] = []
    late: list[str] = []
    verified: list[str] = []

    for sys_name in sorted(exp_set):
        rec = rec_map.get(sys_name)
        if rec is None:
            missing.append(sys_name)
            continue
        st = str(rec.get("status") or "").strip().lower()
        if st not in RECEIPT_OK_STATUSES:
            failed.append({"system": sys_name, "status": st or "unknown"})
            continue
        comp = _parse_date(rec.get("completed_at"))
        if deadline and comp and comp > deadline:
            late.append(sys_name)
        verified.append(sys_name)

    total = len(exp_set)
    ratio = round((len(verified) / total) * 100.0, 2) if total else 100.0
    return {
        "expected_count": total,
        "verified_count": len(verified),
        "completeness_pct": ratio,
        "complete": not missing and not failed,
        "verified_systems": verified,
        "missing_systems": missing,
        "failed_systems": failed,
        "late_systems": late,
    }


def compute_compliance_scorecard(args: dict[str, Any]) -> dict[str, Any]:
    ev = evaluate_dsr_slas(args)
    c = ev["counts"]
    total = ev["total_requests"]
    if total == 0:
        return {"as_of": ev["as_of"], "total_requests": 0, "score": 100.0, "grade": "A", "on_time_rate_pct": 100.0, "breached_open": 0, "completed_late": 0}

    bad = c["breached"] + c["completed_late"]
    on_time_rate = ((total - bad) / total) * 100.0
    cycles = [it["age_or_cycle_days"] for it in ev["items"] if it["sla_state"].startswith("completed_")]
    avg_cycle = round(sum(cycles) / len(cycles), 2) if cycles else None
    score = round(max(0.0, min(100.0, on_time_rate)), 2)
    grade = "A" if score >= 95 else "B" if score >= 85 else "C" if score >= 70 else "D" if score >= 50 else "F"

    return {
        "as_of": ev["as_of"],
        "total_requests": total,
        "score": score,
        "grade": grade,
        "on_time_rate_pct": round(on_time_rate, 2),
        "breached_open": c["breached"],
        "completed_late": c["completed_late"],
        "avg_completed_cycle_days": avg_cycle,
        "counts": c,
    }


def generate_dsr_queue_plan(args: dict[str, Any]) -> dict[str, Any]:
    ev = evaluate_dsr_slas(args)
    state_rank = {"breached": 0, "due_soon": 1, "on_track": 2}
    open_items = [it for it in ev["items"] if it["sla_state"] in state_rank]
    open_items.sort(key=lambda it: (state_rank[it["sla_state"]], it["days_remaining"], it["id"]))
    return {
        "as_of": ev["as_of"],
        "open_count": len(open_items),
        "urgent_count": sum(1 for it in open_items if it["sla_state"] in ("breached", "due_soon")),
        "queue": open_items,
    }


_HANDLERS = {
    "evaluate_dsr_slas": evaluate_dsr_slas,
    "verify_deletion_receipts": verify_deletion_receipts,
    "validate_extension": validate_extension,
    "compute_compliance_scorecard": compute_compliance_scorecard,
    "generate_dsr_queue_plan": generate_dsr_queue_plan,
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
    parser = argparse.ArgumentParser(description="GDPR/CCPA DSR SLA tracker CLI.")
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
