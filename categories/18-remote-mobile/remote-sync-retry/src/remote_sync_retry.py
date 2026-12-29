"""Idempotent client sync journal auditor, checkpoint planner, and replay verifier (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-remote-sync-retry"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_sync_journal",
        "description": "Audit sync journal ops for sequence ordering, duplicate op_ids, gaps, and partial batches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ops": {"type": "array", "items": {"type": "object"}},
                "max_attempts": {"type": "integer"},
            },
            "required": ["ops"],
        },
    },
    {
        "name": "plan_replay_checkpoint",
        "description": "Compute contiguous acknowledged checkpoint, pending ops, and poisoned ops.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ops": {"type": "array", "items": {"type": "object"}},
                "max_attempts": {"type": "integer"},
            },
            "required": ["ops"],
        },
    },
    {
        "name": "deduplicate_journal_ops",
        "description": "Collapse duplicate op_ids preserving canonical ack status and attempt counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ops": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["ops"],
        },
    },
    {
        "name": "simulate_retry_replay",
        "description": "Simulate replaying journal entries through an idempotency store.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ops": {"type": "array", "items": {"type": "object"}},
                "already_applied_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["ops"],
        },
    },
]


def _validate_ops(ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(ops, list):
        raise ValueError("ops must be a list")
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(ops):
        if not isinstance(item, dict) or "seq" not in item:
            raise ValueError(f"ops[{idx}] must be an object with seq")
        seq = int(item["seq"])
        if seq < 1:
            raise ValueError(f"ops[{idx}].seq must be >= 1")
        out.append({
            "seq": seq,
            "op_id": str(item.get("op_id") or "").strip(),
            "batch_id": str(item.get("batch_id") or "").strip(),
            "entity_id": str(item.get("entity_id") or "").strip(),
            "action": str(item.get("action") or "upsert").strip().lower(),
            "acked": bool(item.get("acked", False)),
            "attempts": max(0, int(item.get("attempts", 0))),
        })
    return out


def audit_sync_journal(ops: list[dict[str, Any]], max_attempts: int = 5) -> dict[str, Any]:
    """Check journal invariants including monotonic sequence, UUID uniqueness, and batch integrity."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")
    norm = _validate_ops(ops)
    findings: list[dict[str, Any]] = []
    seen_op_ids: set[str] = set()
    batch_states: dict[str, set[bool]] = {}
    prev_seq = 0

    for idx, op in enumerate(norm):
        seq = op["seq"]
        if not op["op_id"]:
            findings.append({"code": "SYN-001", "severity": "critical", "seq": seq, "message": "Missing idempotent op_id."})
        elif op["op_id"] in seen_op_ids:
            findings.append({"code": "SYN-002", "severity": "warning", "seq": seq, "message": f"Duplicate op_id '{op['op_id']}' detected."})
        else:
            seen_op_ids.add(op["op_id"])

        if idx > 0 and seq <= prev_seq:
            findings.append({"code": "SYN-003", "severity": "high", "seq": seq, "message": f"Non-monotonic sequence {seq} after {prev_seq}."})
        elif idx > 0 and seq > prev_seq + 1:
            findings.append({"code": "SYN-004", "severity": "high", "seq": seq, "message": f"Sequence gap between {prev_seq} and {seq}."})
        prev_seq = seq

        if not op["acked"] and op["attempts"] >= max_attempts:
            findings.append({"code": "SYN-005", "severity": "critical", "seq": seq, "message": f"Op reached retry ceiling ({op['attempts']}/{max_attempts})."})

        if op["batch_id"]:
            batch_states.setdefault(op["batch_id"], set()).add(op["acked"])

    for bid, states in sorted(batch_states.items()):
        if len(states) > 1:
            findings.append({"code": "SYN-006", "severity": "warning", "seq": 0, "message": f"Partial batch acknowledgement detected on batch '{bid}'."})

    crit = sum(1 for f in findings if f["severity"] == "critical")
    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if crit > 0 else ("warn" if high > 0 or warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "op_count": len(norm),
        "status": status,
        "critical_count": crit,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def deduplicate_journal_ops(ops: list[dict[str, Any]]) -> dict[str, Any]:
    """Collapse duplicate op_ids keeping acked entries and highest attempt counts."""
    norm = _validate_ops(ops)
    by_id: dict[str, dict[str, Any]] = {}
    passthrough: list[dict[str, Any]] = []
    collapsed = 0

    for op in norm:
        oid = op["op_id"]
        if not oid:
            passthrough.append(op)
            continue
        if oid not in by_id:
            by_id[oid] = dict(op)
        else:
            collapsed += 1
            cur = by_id[oid]
            cur["acked"] = cur["acked"] or op["acked"]
            cur["attempts"] = max(cur["attempts"], op["attempts"])
            cur["seq"] = min(cur["seq"], op["seq"])

    deduped = sorted(list(by_id.values()) + passthrough, key=lambda o: o["seq"])
    return {
        "plugin_id": PLUGIN_ID,
        "input_count": len(norm),
        "output_count": len(deduped),
        "collapsed_duplicates": collapsed,
        "ops": deduped,
    }


def plan_replay_checkpoint(ops: list[dict[str, Any]], max_attempts: int = 5) -> dict[str, Any]:
    """Compute highest contiguous acked checkpoint, pending retries, and poisoned ops."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")
    deduped = deduplicate_journal_ops(ops)["ops"]
    committed_seq = 0
    broken_chain = False
    pending: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []

    for op in deduped:
        if not broken_chain and op["acked"] and op["seq"] == committed_seq + 1:
            committed_seq = op["seq"]
        else:
            broken_chain = True
            if not op["acked"]:
                if op["attempts"] >= max_attempts:
                    quarantined.append(op)
                else:
                    pending.append(op)

    return {
        "plugin_id": PLUGIN_ID,
        "committed_checkpoint_seq": committed_seq,
        "pending_replay_count": len(pending),
        "quarantined_count": len(quarantined),
        "pending_ops": pending,
        "quarantined_ops": quarantined,
    }


def simulate_retry_replay(
    ops: list[dict[str, Any]],
    already_applied_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Simulate idempotent replay of journal operations."""
    norm = _validate_ops(ops)
    applied: set[str] = {str(x).strip() for x in (already_applied_ids or []) if str(x).strip()}
    newly_applied = 0
    skipped_duplicate = 0
    rejected_missing_id = 0
    log: list[dict[str, Any]] = []

    for op in norm:
        oid = op["op_id"]
        if not oid:
            rejected_missing_id += 1
            log.append({"seq": op["seq"], "outcome": "rejected_missing_id"})
            continue
        if oid in applied:
            skipped_duplicate += 1
            log.append({"seq": op["seq"], "op_id": oid, "outcome": "skipped_duplicate"})
            continue
        applied.add(oid)
        newly_applied += 1
        log.append({"seq": op["seq"], "op_id": oid, "outcome": "applied"})

    return {
        "plugin_id": PLUGIN_ID,
        "total_input_ops": len(norm),
        "newly_applied": newly_applied,
        "skipped_duplicate": skipped_duplicate,
        "rejected_missing_id": rejected_missing_id,
        "total_unique_applied": len(applied),
        "double_apply_count": 0,
        "replay_log": log,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for remote-sync-retry."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "audit_sync_journal":
        return audit_sync_journal(**args)
    if name == "plan_replay_checkpoint":
        return plan_replay_checkpoint(**args)
    if name == "deduplicate_journal_ops":
        return deduplicate_journal_ops(**args)
    if name == "simulate_retry_replay":
        return simulate_retry_replay(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Client sync journal idempotency verifier.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
