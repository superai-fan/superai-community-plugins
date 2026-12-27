"""Pure-stdlib multi-stage human-in-the-loop approval policy and audit engine."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-approval-gate-flow"

_VALID_MODES = ("sequential", "parallel")
_VALID_RULES = ("all", "any", "quorum")
_VALID_DECISIONS = ("approve", "reject", "abstain")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_policy",
        "description": "Validate a multi-stage approval policy definition and delegation map.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
    {
        "name": "evaluate_gate",
        "description": "Evaluate approval actions against sequential/parallel/quorum, delegation, and CoI rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "requester": {"type": "string"},
                "actions": {"type": "array", "items": {"type": "object"}},
                "now_min": {"type": "number", "minimum": 0},
                "delegations": {"type": "object"},
            },
            "required": ["policy", "requester", "actions"],
        },
    },
    {
        "name": "check_escalations",
        "description": "Identify pending approval stages whose escalation timers have elapsed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "requester": {"type": "string"},
                "actions": {"type": "array", "items": {"type": "object"}},
                "now_min": {"type": "number", "minimum": 0},
                "delegations": {"type": "object"},
            },
            "required": ["policy", "requester", "actions", "now_min"],
        },
    },
    {
        "name": "build_audit_log",
        "description": "Emit a deterministic SHA-256 hash-chained audit log for an approval evaluation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "requester": {"type": "string"},
                "actions": {"type": "array", "items": {"type": "object"}},
                "now_min": {"type": "number", "minimum": 0},
                "delegations": {"type": "object"},
            },
            "required": ["policy", "requester", "actions"],
        },
    },
    {
        "name": "simulate_approval_path",
        "description": "Report remaining approvals needed and blockers for each stage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
                "requester": {"type": "string"},
                "actions": {"type": "array", "items": {"type": "object"}},
                "delegations": {"type": "object"},
            },
            "required": ["policy", "requester", "actions"],
        },
    },
]


def _required_count(stage: dict[str, Any], pool_size: int) -> int:
    rule = str(stage.get("rule", "all")).strip().lower()
    if rule == "any":
        return 1
    if rule == "quorum":
        return int(stage.get("quorum", 1))
    return pool_size


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Validate an approval gate policy structure and stage parameters."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    errors: list[str] = []
    warnings: list[str] = []

    mode = str(policy.get("mode", "sequential")).strip().lower()
    if mode not in _VALID_MODES:
        errors.append(f"mode must be one of {_VALID_MODES}, got '{mode}'")

    stages = policy.get("stages")
    if not isinstance(stages, list) or not stages:
        errors.append("stages must be a non-empty list")
        stages = []

    seen_ids: set[str] = set()
    for idx, stage in enumerate(stages):
        if not isinstance(stage, dict):
            errors.append(f"stage[{idx}] must be an object")
            continue
        sid = str(stage.get("id") or f"stage_{idx + 1}")
        if sid in seen_ids:
            errors.append(f"duplicate stage id: '{sid}'")
        seen_ids.add(sid)

        rule = str(stage.get("rule", "all")).strip().lower()
        if rule not in _VALID_RULES:
            errors.append(f"stage '{sid}': rule must be one of {_VALID_RULES}")

        approvers = stage.get("approvers")
        if not isinstance(approvers, list) or not approvers:
            errors.append(f"stage '{sid}': approvers must be a non-empty list")
            continue
        unique_approvers = {str(a).strip() for a in approvers if str(a).strip()}
        if len(unique_approvers) != len(approvers):
            warnings.append(f"stage '{sid}': duplicate entries in approvers list")

        if rule == "quorum":
            q = stage.get("quorum")
            if not isinstance(q, int) or isinstance(q, bool) or q < 1:
                errors.append(f"stage '{sid}': quorum must be an integer >= 1")
            elif q > len(unique_approvers):
                errors.append(f"stage '{sid}': quorum ({q}) exceeds unique approvers ({len(unique_approvers)})")

        esc_min = stage.get("escalation_timeout_min")
        if esc_min is not None:
            if not isinstance(esc_min, (int, float)) or isinstance(esc_min, bool) or esc_min < 0:
                errors.append(f"stage '{sid}': escalation_timeout_min must be >= 0")
            elif not stage.get("escalate_to"):
                warnings.append(f"stage '{sid}': escalation_timeout_min set without escalate_to targets")

    if bool(policy.get("allow_self_approval", False)):
        warnings.append("allow_self_approval is enabled; segregation-of-duties control is weakened")

    delegations = policy.get("delegations")
    if delegations is not None and not isinstance(delegations, dict):
        errors.append("delegations must be an object mapping delegate -> principal or principal -> delegates")

    return {
        "valid": len(errors) == 0,
        "mode": mode,
        "stage_count": len(stages),
        "errors": errors,
        "warnings": warnings,
    }


def _normalize_delegations(raw: dict[str, Any] | None) -> dict[str, set[str]]:
    """Return map of principal -> authorized delegate set."""
    result: dict[str, set[str]] = {}
    if not raw:
        return result
    if not isinstance(raw, dict):
        raise ValueError("delegations must be an object")
    for principal, delegates in raw.items():
        p_id = str(principal).strip()
        if isinstance(delegates, str):
            result.setdefault(p_id, set()).add(delegates.strip())
        elif isinstance(delegates, list):
            for d in delegates:
                result.setdefault(p_id, set()).add(str(d).strip())
        else:
            raise ValueError(f"delegation entry for '{p_id}' must be a string or list of strings")
    return result


def evaluate_gate(
    policy: dict[str, Any],
    requester: str,
    actions: list[dict[str, Any]],
    now_min: float = 0.0,
    delegations: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate approval actions against policy, CoI, delegation, and quorum rules."""
    if not isinstance(requester, str) or not requester.strip():
        raise ValueError("requester must be a non-empty string")
    if not isinstance(actions, list):
        raise ValueError("actions must be a list of objects")
    validation = validate_policy(policy)
    if not validation["valid"]:
        raise ValueError("Invalid policy: " + "; ".join(validation["errors"]))

    mode = validation["mode"]
    allow_self = bool(policy.get("allow_self_approval", False))
    merged_delegations = _normalize_delegations(policy.get("delegations"))
    for p_id, d_set in _normalize_delegations(delegations).items():
        merged_delegations.setdefault(p_id, set()).update(d_set)

    requester_id = requester.strip()
    stages: list[dict[str, Any]] = policy["stages"]
    stage_map = {str(s.get("id") or f"stage_{i + 1}"): s for i, s in enumerate(stages)}
    stage_order = [str(s.get("id") or f"stage_{i + 1}") for i, s in enumerate(stages)]

    # Track accepted votes per stage keyed by effective approver identity.
    stage_votes: dict[str, dict[str, str]] = {sid: {} for sid in stage_order}
    action_events: list[dict[str, Any]] = []
    coi_violations: list[dict[str, Any]] = []
    stage_unlocked_at: dict[str, float | None] = {sid: (0.0 if i == 0 or mode == "parallel" else None) for i, sid in enumerate(stage_order)}
    stage_completed_at: dict[str, float | None] = {sid: None for sid in stage_order}

    def stage_outcome(sid: str) -> str:
        st = stage_map[sid]
        approvers = {str(a).strip() for a in st["approvers"]}
        if not allow_self:
            eligible = approvers - {requester_id}
        else:
            eligible = approvers
        req = _required_count(st, len(approvers))
        votes = stage_votes[sid]
        approves = sum(1 for v in votes.values() if v == "approve")
        rejects = sum(1 for v in votes.values() if v == "reject")
        remaining_possible = len(eligible - set(votes.keys()))
        fail_on_reject = bool(st.get("reject_veto", True))

        if fail_on_reject and rejects > 0:
            return "rejected"
        if approves >= req:
            return "approved"
        if approves + remaining_possible < req:
            return "rejected"
        return "pending"

    ordered_actions = sorted(
        enumerate(actions),
        key=lambda pair: (float(pair[1].get("t_min", 0.0)), pair[0]),
    )

    for idx, act in ordered_actions:
        if not isinstance(act, dict):
            raise ValueError(f"action[{idx}] must be an object")
        actor = str(act.get("actor", "")).strip()
        sid = str(act.get("stage", "")).strip()
        decision = str(act.get("decision", "")).strip().lower()
        t_min = float(act.get("t_min", 0.0))
        on_behalf_of = str(act.get("on_behalf_of", "")).strip() or actor
        comment = str(act.get("comment", ""))

        rec_base = {
            "t_min": round(t_min, 3),
            "stage": sid,
            "actor": actor,
            "on_behalf_of": on_behalf_of,
            "decision": decision,
            "comment": comment,
        }

        if sid not in stage_map:
            action_events.append({**rec_base, "accepted": False, "reason": "unknown_stage"})
            continue
        if decision not in _VALID_DECISIONS:
            action_events.append({**rec_base, "accepted": False, "reason": "invalid_decision"})
            continue
        if mode == "sequential" and stage_unlocked_at[sid] is None:
            action_events.append({**rec_base, "accepted": False, "reason": "stage_locked_waiting_prior"})
            continue
        if stage_outcome(sid) != "pending":
            action_events.append({**rec_base, "accepted": False, "reason": "stage_already_decided"})
            continue
        if not allow_self and (actor == requester_id or on_behalf_of == requester_id):
            coi_violations.append({**rec_base, "reason": "requester_cannot_approve_own_request"})
            action_events.append({**rec_base, "accepted": False, "reason": "conflict_of_interest"})
            continue

        approvers = {str(a).strip() for a in stage_map[sid]["approvers"]}
        if on_behalf_of not in approvers:
            action_events.append({**rec_base, "accepted": False, "reason": "unauthorized_approver"})
            continue
        if actor != on_behalf_of:
            allowed_delegates = merged_delegations.get(on_behalf_of, set())
            if actor not in allowed_delegates:
                action_events.append({**rec_base, "accepted": False, "reason": "unauthorized_delegate"})
                continue

        if on_behalf_of in stage_votes[sid]:
            action_events.append({**rec_base, "accepted": False, "reason": "duplicate_vote"})
            continue

        stage_votes[sid][on_behalf_of] = decision
        action_events.append({**rec_base, "accepted": True, "reason": "recorded"})

        new_out = stage_outcome(sid)
        if new_out in ("approved", "rejected") and stage_completed_at[sid] is None:
            stage_completed_at[sid] = t_min
            if mode == "sequential" and new_out == "approved":
                pos = stage_order.index(sid)
                if pos + 1 < len(stage_order):
                    nxt = stage_order[pos + 1]
                    if stage_unlocked_at[nxt] is None:
                        stage_unlocked_at[nxt] = t_min

    stage_results: list[dict[str, Any]] = []
    escalations: list[dict[str, Any]] = []
    for sid in stage_order:
        st = stage_map[sid]
        approvers = [str(a).strip() for a in st["approvers"]]
        req = _required_count(st, len(approvers))
        votes = stage_votes[sid]
        status = stage_outcome(sid)
        approves = sum(1 for v in votes.values() if v == "approve")
        rejects = sum(1 for v in votes.values() if v == "reject")
        unlocked_at = stage_unlocked_at[sid]
        esc_timeout = st.get("escalation_timeout_min")
        elapsed = max(0.0, float(now_min) - unlocked_at) if (unlocked_at is not None and status == "pending") else 0.0
        overdue = esc_timeout is not None and status == "pending" and unlocked_at is not None and elapsed >= float(esc_timeout)
        if overdue:
            escalations.append({
                "stage": sid,
                "elapsed_min": round(elapsed, 3),
                "timeout_min": float(esc_timeout),
                "overdue_min": round(elapsed - float(esc_timeout), 3),
                "escalate_to": list(st.get("escalate_to", [])),
            })

        eligible = set(approvers) - ({requester_id} if not allow_self else set())
        pending_approvers = sorted(eligible - set(votes.keys()))
        stage_results.append({
            "id": sid,
            "rule": str(st.get("rule", "all")).strip().lower(),
            "required": req,
            "status": status,
            "approves": approves,
            "rejects": rejects,
            "remaining_needed": max(0, req - approves) if status == "pending" else 0,
            "unlocked_at_min": unlocked_at,
            "completed_at_min": stage_completed_at[sid],
            "pending_approvers": pending_approvers,
            "overdue": overdue,
        })

    statuses = [sr["status"] for sr in stage_results]
    if "rejected" in statuses:
        overall = "rejected"
    elif all(s == "approved" for s in statuses):
        overall = "approved"
    else:
        overall = "pending"

    return {
        "mode": mode,
        "requester": requester_id,
        "status": overall,
        "now_min": round(float(now_min), 3),
        "stage_results": stage_results,
        "escalations": escalations,
        "coi_violations": coi_violations,
        "accepted_action_count": sum(1 for e in action_events if e["accepted"]),
        "rejected_action_count": sum(1 for e in action_events if not e["accepted"]),
        "action_events": action_events,
    }


def check_escalations(
    policy: dict[str, Any],
    requester: str,
    actions: list[dict[str, Any]],
    now_min: float,
    delegations: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Check which pending stages have breached their escalation timeout at now_min."""
    ev = evaluate_gate(policy, requester, actions, now_min=now_min, delegations=delegations)
    return {
        "status": ev["status"],
        "now_min": ev["now_min"],
        "has_escalations": len(ev["escalations"]) > 0,
        "escalations": ev["escalations"],
    }


def build_audit_log(
    policy: dict[str, Any],
    requester: str,
    actions: list[dict[str, Any]],
    now_min: float = 0.0,
    delegations: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a deterministic SHA-256 hash-chained audit log for an approval flow."""
    ev = evaluate_gate(policy, requester, actions, now_min=now_min, delegations=delegations)
    chain: list[dict[str, Any]] = []
    prev_hash = "0" * 64

    raw_entries: list[dict[str, Any]] = []
    for item in ev["action_events"]:
        raw_entries.append({"kind": "action", **item})
    for esc in ev["escalations"]:
        raw_entries.append({"kind": "escalation", "t_min": ev["now_min"], **esc})
    raw_entries.append({"kind": "verdict", "t_min": ev["now_min"], "status": ev["status"], "requester": ev["requester"]})

    for seq, payload in enumerate(raw_entries, start=1):
        canonical = json.dumps({"seq": seq, "prev_hash": prev_hash, "payload": payload}, sort_keys=True, ensure_ascii=False)
        entry_hash = _sha256_hex(canonical)
        chain.append({
            "seq": seq,
            "prev_hash": prev_hash,
            "entry_hash": entry_hash,
            "payload": payload,
        })
        prev_hash = entry_hash

    return {
        "status": ev["status"],
        "entry_count": len(chain),
        "head_hash": prev_hash,
        "entries": chain,
    }


def simulate_approval_path(
    policy: dict[str, Any],
    requester: str,
    actions: list[dict[str, Any]],
    delegations: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute remaining approvals needed and next blockers for each stage."""
    ev = evaluate_gate(policy, requester, actions, now_min=0.0, delegations=delegations)
    next_blockers: list[dict[str, Any]] = []
    total_remaining = 0
    for sr in ev["stage_results"]:
        if sr["status"] == "pending":
            total_remaining += sr["remaining_needed"]
            next_blockers.append({
                "stage": sr["id"],
                "remaining_needed": sr["remaining_needed"],
                "candidate_approvers": sr["pending_approvers"],
                "unlocked": sr["unlocked_at_min"] is not None,
            })
    return {
        "status": ev["status"],
        "total_remaining_approvals": total_remaining,
        "next_blockers": next_blockers,
        "stage_results": ev["stage_results"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_policy":
            result = validate_policy(args["policy"])
        elif tool_name == "evaluate_gate":
            result = evaluate_gate(
                args["policy"],
                str(args["requester"]),
                args["actions"],
                float(args.get("now_min", 0.0)),
                args.get("delegations"),
            )
        elif tool_name == "check_escalations":
            result = check_escalations(
                args["policy"],
                str(args["requester"]),
                args["actions"],
                float(args["now_min"]),
                args.get("delegations"),
            )
        elif tool_name == "build_audit_log":
            result = build_audit_log(
                args["policy"],
                str(args["requester"]),
                args["actions"],
                float(args.get("now_min", 0.0)),
                args.get("delegations"),
            )
        elif tool_name == "simulate_approval_path":
            result = simulate_approval_path(
                args["policy"],
                str(args["requester"]),
                args["actions"],
                args.get("delegations"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Multi-stage approval gate flow engine")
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
