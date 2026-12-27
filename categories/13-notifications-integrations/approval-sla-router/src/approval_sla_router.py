"""Multi-Stage Approval & Escalation Router (superai-approval-sla-router).

Pure Python 3.12 standard-library evaluator for multi-stage approval DAGs with
quorum checks, cycle-safe out-of-office delegation resolution, SLA timeout
escalations, audit trails, and reminder notification payloads.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-approval-sla-router"
DEFAULT_APPROVAL_BASE = "https://api.example.com/approvals"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "resolve_delegations",
        "description": "Resolve out-of-office delegation chains for a list of approvers with cycle detection and hop limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "approvers": {"type": "array", "items": {"type": "string"}},
                "delegations": {"type": "object", "default": {}},
                "max_hops": {"type": "integer", "minimum": 1, "maximum": 10, "default": 5},
            },
            "required": ["approvers"],
        },
    },
    {
        "name": "evaluate_approval_dag",
        "description": "Evaluate a multi-stage approval DAG with dependencies, quorum rules, OOO delegations, SLA status, and audit trail.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request_id": {"type": "string"},
                "title": {"type": "string", "default": "Change Request"},
                "requested_at": {"type": "string"},
                "now": {"type": "string"},
                "stages": {"type": "array", "items": {"type": "object"}},
                "decisions": {"type": "array", "items": {"type": "object"}, "default": []},
                "delegations": {"type": "object", "default": {}},
            },
            "required": ["request_id", "requested_at", "now", "stages"],
        },
    },
    {
        "name": "plan_timeout_escalations",
        "description": "Identify overdue or approaching-SLA approval stages and compute escalation routing targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request_id": {"type": "string"},
                "title": {"type": "string", "default": "Change Request"},
                "requested_at": {"type": "string"},
                "now": {"type": "string"},
                "stages": {"type": "array", "items": {"type": "object"}},
                "decisions": {"type": "array", "items": {"type": "object"}, "default": []},
                "delegations": {"type": "object", "default": {}},
                "warn_lead_minutes": {"type": "number", "minimum": 0, "default": 60.0},
            },
            "required": ["request_id", "requested_at", "now", "stages"],
        },
    },
    {
        "name": "build_reminder_payloads",
        "description": "Build actionable approval reminder notification payloads with RFC 2606 links and urgency tiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "request_id": {"type": "string"},
                "title": {"type": "string", "default": "Change Request"},
                "requested_at": {"type": "string"},
                "now": {"type": "string"},
                "stages": {"type": "array", "items": {"type": "object"}},
                "decisions": {"type": "array", "items": {"type": "object"}, "default": []},
                "delegations": {"type": "object", "default": {}},
                "warn_lead_minutes": {"type": "number", "minimum": 0, "default": 60.0},
                "base_url": {"type": "string", "default": DEFAULT_APPROVAL_BASE},
            },
            "required": ["request_id", "requested_at", "now", "stages"],
        },
    },
]


def _parse_iso_utc(raw: str, field_name: str = "timestamp") -> datetime:
    text = str(raw or "").strip()
    if not text:
        raise ValueError(f"{field_name} must be a non-empty ISO-8601 string")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 {field_name}: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_delegations(
    approvers: list[str],
    delegations: dict[str, str] | None = None,
    max_hops: int = 5,
) -> dict[str, Any]:
    """Resolve out-of-office delegation chains with cycle detection."""
    if not isinstance(approvers, list):
        raise ValueError("approvers must be a list")
    hops_limit = int(max_hops)
    if hops_limit < 1 or hops_limit > 10:
        raise ValueError("max_hops must be between 1 and 10")

    mapping: dict[str, str] = {}
    for k, v in (delegations or {}).items():
        src = str(k).strip()
        dst = str(v).strip()
        if src and dst:
            mapping[src] = dst

    resolved_list: list[str] = []
    chains: list[dict[str, Any]] = []
    cycles_detected: list[str] = []

    for person in approvers:
        orig = str(person).strip()
        if not orig:
            continue
        chain = [orig]
        seen = {orig}
        current = orig
        cycled = False
        for _ in range(hops_limit):
            nxt = mapping.get(current)
            if not nxt:
                break
            if nxt in seen:
                cycled = True
                cycles_detected.append(orig)
                raise ValueError(f"Delegation cycle detected involving {orig!r} -> {nxt!r}")
            chain.append(nxt)
            seen.add(nxt)
            current = nxt
        if current not in resolved_list:
            resolved_list.append(current)
        chains.append(
            {
                "original": orig,
                "effective": current,
                "delegated": current != orig,
                "hops": len(chain) - 1,
                "chain": chain,
                "cycle": cycled,
            }
        )

    return {
        "effective_approvers": resolved_list,
        "delegated_count": sum(1 for c in chains if c["delegated"]),
        "cycles_detected": cycles_detected,
        "chains": chains,
    }


def _toposort_stages(stages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(stages):
        if not isinstance(raw, dict):
            raise ValueError(f"stages[{idx}] must be an object")
        sid = str(raw.get("id", "")).strip()
        if not sid:
            raise ValueError(f"stages[{idx}].id must be non-empty")
        if sid in by_id:
            raise ValueError(f"Duplicate stage id: {sid!r}")
        by_id[sid] = raw

    for sid, raw in by_id.items():
        for dep in raw.get("depends_on") or []:
            if dep not in by_id:
                raise ValueError(f"Stage {sid!r} depends on unknown stage {dep!r}")

    ordered: list[dict[str, Any]] = []
    visiting: set[str] = set()
    visited: set[str] = set()

    def _visit(sid: str) -> None:
        if sid in visited:
            return
        if sid in visiting:
            raise ValueError(f"Cycle detected in approval DAG at stage {sid!r}")
        visiting.add(sid)
        for dep in by_id[sid].get("depends_on") or []:
            _visit(dep)
        visiting.remove(sid)
        visited.add(sid)
        ordered.append(by_id[sid])

    for sid in by_id:
        _visit(sid)
    return ordered


def evaluate_approval_dag(
    request_id: str,
    requested_at: str,
    now: str,
    stages: list[dict[str, Any]],
    title: str = "Change Request",
    decisions: list[dict[str, Any]] | None = None,
    delegations: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Evaluate a multi-stage approval DAG with quorum, delegation, and audit trail."""
    req_id = str(request_id).strip()
    if not req_id:
        raise ValueError("request_id must be non-empty")
    if not isinstance(stages, list) or not stages:
        raise ValueError("stages must be a non-empty list")

    req_dt = _parse_iso_utc(requested_at, "requested_at")
    now_dt = _parse_iso_utc(now, "now")
    if now_dt < req_dt:
        raise ValueError("now cannot precede requested_at")

    sorted_stages = _toposort_stages(stages)
    decision_map: dict[str, dict[str, dict[str, Any]]] = {}
    audit_trail: list[dict[str, Any]] = []

    for idx, raw_dec in enumerate(decisions or []):
        if not isinstance(raw_dec, dict):
            raise ValueError(f"decisions[{idx}] must be an object")
        sid = str(raw_dec.get("stage_id", "")).strip()
        actor = str(raw_dec.get("approver", "")).strip()
        verdict = str(raw_dec.get("decision", "")).strip().lower()
        dec_dt = _parse_iso_utc(raw_dec.get("timestamp", _fmt_utc(now_dt)), f"decisions[{idx}].timestamp")
        if verdict not in {"approve", "approved", "reject", "rejected"}:
            raise ValueError(f"Unsupported decision verdict: {verdict!r}")
        canonical_verdict = "approved" if verdict.startswith("approve") else "rejected"
        decision_map.setdefault(sid, {})[actor] = {
            "approver": actor,
            "decision": canonical_verdict,
            "timestamp": _fmt_utc(dec_dt),
            "dt": dec_dt,
            "comment": str(raw_dec.get("comment", "")).strip(),
        }
        audit_trail.append(
            {
                "stage_id": sid,
                "actor": actor,
                "decision": canonical_verdict,
                "timestamp": _fmt_utc(dec_dt),
                "comment": str(raw_dec.get("comment", "")).strip(),
            }
        )

    audit_trail.sort(key=lambda row: row["timestamp"])

    stage_results: list[dict[str, Any]] = []
    status_by_id: dict[str, str] = {}
    ready_dt_by_id: dict[str, datetime] = {}

    for raw in sorted_stages:
        sid = str(raw["id"]).strip()
        deps = [str(d).strip() for d in (raw.get("depends_on") or [])]
        raw_approvers = [str(a).strip() for a in (raw.get("approvers") or []) if str(a).strip()]
        if not raw_approvers:
            raise ValueError(f"Stage {sid!r} must define at least one approver")
        quorum = int(raw.get("quorum", 1))
        if quorum < 1 or quorum > len(raw_approvers):
            raise ValueError(f"Stage {sid!r} quorum {quorum} must be in 1..{len(raw_approvers)}")
        sla_hours = float(raw.get("sla_hours", 24.0))
        if sla_hours <= 0:
            raise ValueError(f"Stage {sid!r} sla_hours must be positive")
        escalation_target = str(raw.get("escalation_to", "oncall-lead")).strip() or "oncall-lead"

        delegated = resolve_delegations(raw_approvers, delegations=delegations)
        eff_approvers = delegated["effective_approvers"]
        stage_decs = decision_map.get(sid, {})

        approved_by = [a for a in eff_approvers if stage_decs.get(a, {}).get("decision") == "approved"]
        rejected_by = [a for a in eff_approvers if stage_decs.get(a, {}).get("decision") == "rejected"]
        pending_from = [a for a in eff_approvers if a not in stage_decs]

        dep_statuses = [status_by_id[d] for d in deps]
        if "rejected" in dep_statuses:
            stage_status = "cancelled"
            activated_dt = req_dt
        elif any(s != "approved" for s in dep_statuses):
            stage_status = "blocked"
            activated_dt = req_dt
        else:
            if deps:
                activated_dt = max(ready_dt_by_id[d] for d in deps)
            else:
                activated_dt = req_dt
            if rejected_by:
                stage_status = "rejected"
            elif len(approved_by) >= quorum:
                stage_status = "approved"
            else:
                stage_status = "pending"

        if stage_status == "approved":
            approval_dts = [stage_decs[a]["dt"] for a in approved_by]
            ready_dt_by_id[sid] = max(approval_dts) if approval_dts else now_dt
        else:
            ready_dt_by_id[sid] = activated_dt

        due_dt = activated_dt + timedelta(hours=sla_hours)
        remaining_minutes = round((due_dt - now_dt).total_seconds() / 60.0, 1)
        overdue = stage_status == "pending" and remaining_minutes < 0

        status_by_id[sid] = stage_status
        stage_results.append(
            {
                "id": sid,
                "name": str(raw.get("name", sid)).strip(),
                "depends_on": deps,
                "status": stage_status,
                "quorum": quorum,
                "effective_approvers": eff_approvers,
                "approved_by": approved_by,
                "rejected_by": rejected_by,
                "pending_from": pending_from,
                "escalation_to": escalation_target,
                "sla_hours": sla_hours,
                "activated_at": _fmt_utc(activated_dt),
                "due_at": _fmt_utc(due_dt),
                "minutes_remaining": remaining_minutes if stage_status == "pending" else None,
                "overdue": overdue,
                "delegation_chains": delegated["chains"],
            }
        )

    statuses = [s["status"] for s in stage_results]
    if "rejected" in statuses:
        overall = "rejected"
    elif all(st == "approved" for st in statuses):
        overall = "approved"
    else:
        overall = "in_progress"

    return {
        "request_id": req_id,
        "title": str(title).strip() or "Change Request",
        "overall_status": overall,
        "evaluated_at": _fmt_utc(now_dt),
        "stage_count": len(stage_results),
        "pending_stage_count": sum(1 for s in stage_results if s["status"] == "pending"),
        "overdue_stage_count": sum(1 for s in stage_results if s["overdue"]),
        "stages": stage_results,
        "audit_trail": audit_trail,
    }


def plan_timeout_escalations(
    request_id: str,
    requested_at: str,
    now: str,
    stages: list[dict[str, Any]],
    title: str = "Change Request",
    decisions: list[dict[str, Any]] | None = None,
    delegations: dict[str, str] | None = None,
    warn_lead_minutes: float = 60.0,
) -> dict[str, Any]:
    """Identify overdue or due-soon stages and plan escalation routing targets."""
    lead = float(warn_lead_minutes)
    if lead < 0:
        raise ValueError("warn_lead_minutes must be non-negative")

    evaluation = evaluate_approval_dag(
        request_id=request_id,
        requested_at=requested_at,
        now=now,
        stages=stages,
        title=title,
        decisions=decisions,
        delegations=delegations,
    )

    escalations: list[dict[str, Any]] = []
    for stage in evaluation["stages"]:
        if stage["status"] != "pending":
            continue
        rem = stage["minutes_remaining"]
        if rem is None:
            continue
        if rem < 0:
            urgency = "overdue"
            targets = [stage["escalation_to"]] + list(stage["pending_from"])
            reason = f"Stage {stage['id']} exceeded SLA by {abs(rem):.1f} minutes"
        elif rem <= lead:
            urgency = "due_soon"
            targets = list(stage["pending_from"])
            reason = f"Stage {stage['id']} SLA expires in {rem:.1f} minutes"
        else:
            urgency = "normal"
            targets = list(stage["pending_from"])
            reason = f"Stage {stage['id']} pending with {rem:.1f} minutes remaining"

        dedup_targets: list[str] = []
        for t in targets:
            if t not in dedup_targets:
                dedup_targets.append(t)

        escalations.append(
            {
                "stage_id": stage["id"],
                "stage_name": stage["name"],
                "urgency": urgency,
                "minutes_remaining": rem,
                "due_at": stage["due_at"],
                "route_to": dedup_targets,
                "reason": reason,
            }
        )

    return {
        "request_id": evaluation["request_id"],
        "overall_status": evaluation["overall_status"],
        "overdue_count": sum(1 for e in escalations if e["urgency"] == "overdue"),
        "due_soon_count": sum(1 for e in escalations if e["urgency"] == "due_soon"),
        "escalations": escalations,
    }


def build_reminder_payloads(
    request_id: str,
    requested_at: str,
    now: str,
    stages: list[dict[str, Any]],
    title: str = "Change Request",
    decisions: list[dict[str, Any]] | None = None,
    delegations: dict[str, str] | None = None,
    warn_lead_minutes: float = 60.0,
    base_url: str = DEFAULT_APPROVAL_BASE,
) -> dict[str, Any]:
    """Generate actionable reminder payloads with RFC 2606 deep-link URLs."""
    base = str(base_url or DEFAULT_APPROVAL_BASE).strip().rstrip("/")
    lowered = base.lower()
    if not (lowered.startswith("https://") or lowered.startswith("http://")):
        raise ValueError(f"Unsupported base_url scheme: {base_url!r}")

    plan = plan_timeout_escalations(
        request_id=request_id,
        title=title,
        requested_at=requested_at,
        now=now,
        stages=stages,
        decisions=decisions,
        delegations=delegations,
        warn_lead_minutes=warn_lead_minutes,
    )
    deep_link = f"{base}/{plan['request_id'].lower()}"

    reminders: list[dict[str, Any]] = []
    for esc in plan["escalations"]:
        badge = {"overdue": "ESCALATE", "due_soon": "REMINDER", "normal": "PENDING"}[esc["urgency"]]
        reminders.append(
            {
                "channel_priority": "high" if esc["urgency"] == "overdue" else ("medium" if esc["urgency"] == "due_soon" else "low"),
                "subject": f"[{badge}] {plan['request_id']} — {title} ({esc['stage_name']})",
                "recipients": esc["route_to"],
                "body": f"{esc['reason']}. Due at {esc['due_at']}. Review and respond: {deep_link}",
                "action_url": deep_link,
                "stage_id": esc["stage_id"],
                "urgency": esc["urgency"],
            }
        )

    return {
        "request_id": plan["request_id"],
        "overall_status": plan["overall_status"],
        "reminder_count": len(reminders),
        "action_url": deep_link,
        "reminders": reminders,
    }


TOOL_HANDLERS = {
    "resolve_delegations": resolve_delegations,
    "evaluate_approval_dag": evaluate_approval_dag,
    "plan_timeout_escalations": plan_timeout_escalations,
    "build_reminder_payloads": build_reminder_payloads,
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
    parser = argparse.ArgumentParser(description="Multi-Stage Approval & Escalation Router CLI")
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
