"""Tamper-evident SHA-256 hash-chained agent policy audit trail and HITL approval receipt verifier."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-agent-guard-trace"

GENESIS_HASH = "0" * 64
HIGH_RISK_LEVELS = frozenset({"high", "critical"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "seal_audit_chain",
        "description": "Attach sequential SHA-256 prev_hash and entry_hash values to agent audit events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "genesis_hash": {"type": "string", "default": GENESIS_HASH},
            },
            "required": ["events"],
        },
    },
    {
        "name": "verify_audit_chain",
        "description": "Verify SHA-256 chain continuity, genesis anchor, and monotonic timestamps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "genesis_hash": {"type": "string", "default": GENESIS_HASH},
            },
            "required": ["events"],
        },
    },
    {
        "name": "audit_hitl_approvals",
        "description": "Ensure every allowed high-risk or critical action carries a valid human-approval receipt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "require_for_risks": {"type": "array", "items": {"type": "string"}},
                "forbid_self_approval": {"type": "boolean", "default": True},
            },
            "required": ["events"],
        },
    },
    {
        "name": "summarize_policy_compliance",
        "description": "Summarize decision counts, risk distribution, block rate, and approval coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "genesis_hash": {"type": "string", "default": GENESIS_HASH},
            },
            "required": ["events"],
        },
    },
]


def _canonical_payload(event: dict[str, Any]) -> str:
    stripped = {k: v for k, v in event.items() if k not in ("entry_hash", "prev_hash")}
    return json.dumps(stripped, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _compute_entry_hash(prev_hash: str, event: dict[str, Any]) -> str:
    raw = f"{prev_hash}|{_canonical_payload(event)}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def seal_audit_chain(
    events: list[dict[str, Any]],
    genesis_hash: str = GENESIS_HASH,
) -> dict[str, Any]:
    """Produce a tamper-evident SHA-256 hash-chained copy of the audit event list."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    prev = str(genesis_hash)
    sealed: list[dict[str, Any]] = []
    for idx, raw in enumerate(events):
        if not isinstance(raw, dict):
            raise ValueError(f"event at index {idx} must be an object")
        rec = {k: v for k, v in raw.items() if k not in ("entry_hash", "prev_hash")}
        rec.setdefault("id", f"evt-{idx + 1}")
        entry_hash = _compute_entry_hash(prev, rec)
        sealed.append({**rec, "prev_hash": prev, "entry_hash": entry_hash})
        prev = entry_hash
    return {
        "plugin_id": PLUGIN_ID,
        "genesis_hash": str(genesis_hash),
        "head_hash": prev,
        "event_count": len(sealed),
        "sealed_events": sealed,
    }


def verify_audit_chain(
    events: list[dict[str, Any]],
    genesis_hash: str = GENESIS_HASH,
) -> dict[str, Any]:
    """Verify hash links, genesis anchor, and optional timestamp ordering."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    prev = str(genesis_hash)
    last_ts: float | None = None
    broken_links: list[dict[str, Any]] = []
    timestamp_anomalies: list[dict[str, Any]] = []

    for idx, raw in enumerate(events):
        if not isinstance(raw, dict):
            raise ValueError(f"event at index {idx} must be an object")
        eid = str(raw.get("id", f"evt-{idx + 1}"))
        got_prev = str(raw.get("prev_hash", ""))
        got_hash = str(raw.get("entry_hash", ""))
        expected_hash = _compute_entry_hash(prev, raw)

        if got_prev != prev:
            broken_links.append({"index": idx, "id": eid, "reason": "prev_hash_mismatch"})
        elif got_hash != expected_hash:
            broken_links.append({"index": idx, "id": eid, "reason": "entry_hash_tampered"})
        prev = expected_hash if not got_hash else got_hash

        ts_val = raw.get("timestamp")
        if isinstance(ts_val, (int, float)):
            if last_ts is not None and float(ts_val) < last_ts:
                timestamp_anomalies.append({"index": idx, "id": eid, "prev_ts": last_ts, "ts": float(ts_val)})
            last_ts = float(ts_val)

    valid = (len(broken_links) == 0) and (len(timestamp_anomalies) == 0)
    return {
        "plugin_id": PLUGIN_ID,
        "event_count": len(events),
        "chain_valid": len(broken_links) == 0,
        "timestamps_monotonic": len(timestamp_anomalies) == 0,
        "integrity_ok": valid,
        "broken_links": broken_links,
        "timestamp_anomalies": timestamp_anomalies,
        "head_hash": prev,
    }


def _has_valid_receipt(
    event: dict[str, Any],
    forbid_self_approval: bool,
) -> tuple[bool, str]:
    receipt = event.get("approval")
    if not isinstance(receipt, dict):
        return False, "missing_approval_receipt"
    approver = str(receipt.get("approver", "")).strip()
    receipt_id = str(receipt.get("receipt_id", "")).strip()
    status = str(receipt.get("status", "")).lower()
    actor = str(event.get("actor", "")).strip()
    if status != "approved":
        return False, f"invalid_receipt_status:{status or 'empty'}"
    if not approver or not receipt_id:
        return False, "incomplete_receipt_fields"
    if forbid_self_approval and actor and approver.lower() == actor.lower():
        return False, "self_approval_forbidden"
    return True, "ok"


def audit_hitl_approvals(
    events: list[dict[str, Any]],
    require_for_risks: list[str] | None = None,
    forbid_self_approval: bool = True,
) -> dict[str, Any]:
    """Audit mandatory human-approval receipts on high-risk allowed events."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    risk_set = {str(r).lower() for r in (require_for_risks or list(HIGH_RISK_LEVELS))}
    required_count = 0
    approved_count = 0
    violations: list[dict[str, Any]] = []

    for idx, raw in enumerate(events):
        if not isinstance(raw, dict):
            raise ValueError(f"event at index {idx} must be an object")
        risk = str(raw.get("risk", "low")).lower()
        decision = str(raw.get("decision", "allow")).lower()
        if risk in risk_set and decision in ("allow", "executed", "approved"):
            required_count += 1
            ok, reason = _has_valid_receipt(raw, forbid_self_approval=bool(forbid_self_approval))
            if ok:
                approved_count += 1
            else:
                violations.append({
                    "id": str(raw.get("id", f"evt-{idx + 1}")),
                    "action": str(raw.get("action", "unknown")),
                    "risk": risk,
                    "actor": str(raw.get("actor", "")),
                    "reason": reason,
                })

    coverage = round(approved_count / required_count, 4) if required_count > 0 else 1.0
    return {
        "plugin_id": PLUGIN_ID,
        "high_risk_allowed_count": required_count,
        "valid_approval_count": approved_count,
        "approval_coverage": coverage,
        "violation_count": len(violations),
        "compliant": len(violations) == 0,
        "violations": violations,
    }


def summarize_policy_compliance(
    events: list[dict[str, Any]],
    genesis_hash: str = GENESIS_HASH,
) -> dict[str, Any]:
    """Generate overall compliance summary combining decisions, risks, HITL, and chain checks."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    decisions: Counter[str] = Counter()
    risks: Counter[str] = Counter()
    policies: Counter[str] = Counter()
    for ev in events:
        if not isinstance(ev, dict):
            raise ValueError("each event must be an object")
        decisions[str(ev.get("decision", "allow")).lower()] += 1
        risks[str(ev.get("risk", "low")).lower()] += 1
        if ev.get("policy_id"):
            policies[str(ev["policy_id"])] += 1

    hitl = audit_hitl_approvals(events)
    has_hashes = any("entry_hash" in ev for ev in events if isinstance(ev, dict))
    chain_ok = verify_audit_chain(events, genesis_hash=genesis_hash)["integrity_ok"] if has_hashes else None
    total = max(1, len(events))
    blocked = decisions.get("block", 0) + decisions.get("deny", 0)
    return {
        "plugin_id": PLUGIN_ID,
        "event_count": len(events),
        "decision_counts": dict(sorted(decisions.items())),
        "risk_counts": dict(sorted(risks.items())),
        "top_policies": dict(policies.most_common(5)),
        "block_rate": round(blocked / total, 4) if events else 0.0,
        "hitl_coverage": hitl["approval_coverage"],
        "hitl_compliant": hitl["compliant"],
        "chain_integrity_ok": chain_ok,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "seal_audit_chain":
        return seal_audit_chain(events=args["events"], genesis_hash=str(args.get("genesis_hash", GENESIS_HASH)))
    if name == "verify_audit_chain":
        return verify_audit_chain(events=args["events"], genesis_hash=str(args.get("genesis_hash", GENESIS_HASH)))
    if name == "audit_hitl_approvals":
        return audit_hitl_approvals(
            events=args["events"],
            require_for_risks=args.get("require_for_risks"),
            forbid_self_approval=bool(args.get("forbid_self_approval", True)),
        )
    if name == "summarize_policy_compliance":
        return summarize_policy_compliance(
            events=args["events"],
            genesis_hash=str(args.get("genesis_hash", GENESIS_HASH)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool invocation."""
    parser = argparse.ArgumentParser(description="Policy Audit Trail & Approval Log Engine CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tool specs")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
