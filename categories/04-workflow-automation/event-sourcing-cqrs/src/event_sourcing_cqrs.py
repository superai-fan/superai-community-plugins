"""Pure-stdlib CQRS command, event, and read-model projection validator."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-event-sourcing-cqrs"

_VALID_REDUCERS = ("upsert", "sum", "count", "delete")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_cqrs_spec",
        "description": "Validate CQRS commands, event versions, and projection subscriptions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "simulate_projection_rebuild",
        "description": "Replay ordered events into a read model and check parity with an expected snapshot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "subscribed_types": {"type": "array", "items": {"type": "string"}},
                "expected_model": {"type": "object"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "check_command_idempotency",
        "description": "Inspect command submissions for duplicate command IDs and payload conflicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "commands": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["commands"],
        },
    },
    {
        "name": "estimate_read_lag",
        "description": "Simulate write-to-projection eventual-consistency lag bounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "write_rps": {"type": "number", "minimum": 0.1},
                "projector_rps": {"type": "number", "minimum": 0.1},
                "poll_interval_ms": {"type": "number", "minimum": 0},
                "burst_duration_sec": {"type": "number", "minimum": 0},
            },
            "required": ["write_rps", "projector_rps"],
        },
    },
    {
        "name": "audit_cqrs_architecture",
        "description": "Score CQRS readiness across idempotency, versioning, rebuilds, and lag controls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
            },
            "required": ["spec"],
        },
    },
]


def _digest(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def validate_cqrs_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """Validate CQRS command, event, and projection definitions."""
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")
    errors: list[str] = []
    warnings: list[str] = []

    commands = spec.get("commands", [])
    events = spec.get("events", [])
    projections = spec.get("projections", [])

    if not isinstance(commands, list) or not isinstance(events, list) or not isinstance(projections, list):
        raise ValueError("commands, events, and projections must be lists")

    cmd_names: set[str] = set()
    event_names: set[str] = set()
    versions_by_event: dict[str, list[int]] = {}

    for c in commands:
        name = str(c.get("name", "")).strip()
        if not name:
            errors.append("command missing 'name'")
            continue
        if name in cmd_names:
            errors.append(f"duplicate command '{name}'")
        cmd_names.add(name)
        if not bool(c.get("idempotent", False)) and not c.get("idempotency_key"):
            warnings.append(f"command '{name}' lacks idempotency key or flag")

    for e in events:
        name = str(e.get("name", "")).strip()
        ver = int(e.get("version", 1))
        if not name:
            errors.append("event missing 'name'")
            continue
        event_names.add(name)
        versions_by_event.setdefault(name, []).append(ver)

    for ename, vers in versions_by_event.items():
        s_vers = sorted(vers)
        if len(s_vers) != len(set(s_vers)):
            errors.append(f"event '{ename}' has duplicate version numbers")
        if s_vers != list(range(1, max(s_vers) + 1)):
            warnings.append(f"event '{ename}' has non-contiguous version sequence {s_vers}")

    proj_names: set[str] = set()
    for p in projections:
        pname = str(p.get("name", "")).strip()
        if not pname:
            errors.append("projection missing 'name'")
            continue
        if pname in proj_names:
            errors.append(f"duplicate projection '{pname}'")
        proj_names.add(pname)
        subs = p.get("subscribes", [])
        if not subs:
            warnings.append(f"projection '{pname}' subscribes to no events")
        for ev_ref in subs:
            if ev_ref not in event_names:
                errors.append(f"projection '{pname}' subscribes to unknown event '{ev_ref}'")
        if not bool(p.get("rebuildable", False)):
            warnings.append(f"projection '{pname}' is not marked rebuildable")

    return {
        "valid": len(errors) == 0,
        "command_count": len(cmd_names),
        "event_type_count": len(event_names),
        "projection_count": len(proj_names),
        "errors": errors,
        "warnings": warnings,
    }


def simulate_projection_rebuild(
    events: list[dict[str, Any]],
    subscribed_types: list[str] | None = None,
    expected_model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically rebuild a read-model projection from ordered events."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of objects")
    sub_set = set(subscribed_types) if subscribed_types else None
    model: dict[str, dict[str, Any]] = {}
    applied = 0
    ignored = 0

    for idx, ev in enumerate(events):
        etype = str(ev.get("type", ""))
        if sub_set is not None and etype not in sub_set:
            ignored += 1
            continue
        op = str(ev.get("op", "upsert")).strip().lower()
        if op not in _VALID_REDUCERS:
            raise ValueError(f"event[{idx}]: unsupported reducer op '{op}'")
        entity_id = str(ev.get("id", "")).strip()
        if not entity_id:
            raise ValueError(f"event[{idx}]: 'id' is required")
        applied += 1
        if op == "delete":
            model.pop(entity_id, None)
        elif op == "upsert":
            row = model.setdefault(entity_id, {})
            data = ev.get("data", {})
            if isinstance(data, dict):
                row.update(copy.deepcopy(data))
        elif op == "sum":
            row = model.setdefault(entity_id, {})
            field = str(ev.get("field", "total"))
            val = float(ev.get("value", 0.0))
            row[field] = round(float(row.get(field, 0.0)) + val, 4)
        elif op == "count":
            row = model.setdefault(entity_id, {})
            field = str(ev.get("field", "count"))
            row[field] = int(row.get(field, 0)) + 1

    checksum = _digest(model)
    parity_ok = None
    drift_keys: list[str] = []
    if expected_model is not None:
        exp_keys = set(expected_model.keys())
        mod_keys = set(model.keys())
        drift_keys = sorted((exp_keys ^ mod_keys) | {k for k in exp_keys & mod_keys if expected_model[k] != model[k]})
        parity_ok = len(drift_keys) == 0

    return {
        "events_applied": applied,
        "events_ignored": ignored,
        "entity_count": len(model),
        "checksum": checksum,
        "parity_ok": parity_ok,
        "drift_keys": drift_keys,
        "read_model": model,
    }


def check_command_idempotency(commands: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect duplicate command IDs and conflicting payload mutations."""
    if not isinstance(commands, list):
        raise ValueError("commands must be a list of objects")
    seen: dict[str, str] = {}
    duplicates: list[str] = []
    conflicts: list[str] = []
    missing_id_count = 0

    for idx, cmd in enumerate(commands):
        cid = str(cmd.get("idempotency_key", "")).strip()
        if not cid:
            missing_id_count += 1
            continue
        p_hash = _digest(cmd.get("payload", {}))
        if cid in seen:
            if seen[cid] == p_hash:
                duplicates.append(cid)
            else:
                conflicts.append(cid)
        else:
            seen[cid] = p_hash

    return {
        "command_count": len(commands),
        "unique_keys": len(seen),
        "missing_idempotency_key_count": missing_id_count,
        "safe_duplicate_count": len(duplicates),
        "conflict_count": len(conflicts),
        "conflict_keys": sorted(set(conflicts)),
        "idempotent_clean": missing_id_count == 0 and len(conflicts) == 0,
    }


def estimate_read_lag(
    write_rps: float,
    projector_rps: float,
    poll_interval_ms: float = 100.0,
    burst_duration_sec: float = 5.0,
) -> dict[str, Any]:
    """Estimate eventual-consistency read lag bounds under steady and burst load."""
    if write_rps <= 0 or projector_rps <= 0:
        raise ValueError("write_rps and projector_rps must be > 0")
    sustainable = projector_rps > write_rps
    base_lag_ms = poll_interval_ms / 2.0 + (1000.0 / projector_rps)
    if sustainable:
        burst_backlog = max(0.0, (write_rps - projector_rps * 0.5) * burst_duration_sec) if write_rps > projector_rps * 0.5 else 0.0
        p95_lag_ms = poll_interval_ms + (burst_backlog / projector_rps) * 1000.0
        status = "healthy" if p95_lag_ms < 2000 else "elevated"
    else:
        p95_lag_ms = poll_interval_ms + ((write_rps - projector_rps) * max(1.0, burst_duration_sec) / projector_rps) * 1000.0
        status = "falling_behind"
    return {
        "sustainable": sustainable,
        "status": status,
        "utilization": round(write_rps / projector_rps, 4),
        "est_p50_lag_ms": round(base_lag_ms, 2),
        "est_p95_lag_ms": round(max(base_lag_ms, p95_lag_ms), 2),
    }


def audit_cqrs_architecture(spec: dict[str, Any]) -> dict[str, Any]:
    """Score CQRS readiness across validation, idempotency, and rebuildability."""
    val = validate_cqrs_spec(spec)
    score = 100
    score -= len(val["errors"]) * 25
    score -= len(val["warnings"]) * 8
    score = max(0, score)
    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {
        "score": score,
        "verdict": verdict,
        "valid": val["valid"],
        "error_count": len(val["errors"]),
        "warning_count": len(val["warnings"]),
        "errors": val["errors"],
        "warnings": val["warnings"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_cqrs_spec":
            result = validate_cqrs_spec(args["spec"])
        elif tool_name == "simulate_projection_rebuild":
            result = simulate_projection_rebuild(
                args["events"],
                args.get("subscribed_types"),
                args.get("expected_model"),
            )
        elif tool_name == "check_command_idempotency":
            result = check_command_idempotency(args["commands"])
        elif tool_name == "estimate_read_lag":
            result = estimate_read_lag(
                float(args["write_rps"]),
                float(args["projector_rps"]),
                float(args.get("poll_interval_ms", 100.0)),
                float(args.get("burst_duration_sec", 5.0)),
            )
        elif tool_name == "audit_cqrs_architecture":
            result = audit_cqrs_architecture(args["spec"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="CQRS command/event/projection validator")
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
