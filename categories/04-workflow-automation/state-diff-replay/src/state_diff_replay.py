"""Pure-stdlib event-sourced state reducer, snapshot time-travel, and revision diff simulator."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-state-diff-replay"

_VALID_OPS = ("set", "increment", "delete", "append", "merge")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "replay_events",
        "description": "Apply ordered domain events with snapshot capture and invariant checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "initial_state": {"type": "object"},
                "base_version": {"type": "integer", "minimum": 0},
                "snapshot_every": {"type": "integer", "minimum": 1},
                "invariants": {"type": "object"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "time_travel_at",
        "description": "Reconstruct state at target_version using nearest snapshot plus delta replay.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "target_version": {"type": "integer", "minimum": 0},
                "snapshots": {"type": "array", "items": {"type": "object"}},
                "initial_state": {"type": "object"},
            },
            "required": ["events", "target_version"],
        },
    },
    {
        "name": "diff_revisions",
        "description": "Compute deep structural differences between two state dicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "before": {"type": "object"},
                "after": {"type": "object"},
            },
            "required": ["before", "after"],
        },
    },
    {
        "name": "verify_event_stream",
        "description": "Check monotonic versions, duplicates, version gaps, and invariants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "invariants": {"type": "object"},
                "base_version": {"type": "integer", "minimum": 0},
            },
            "required": ["events"],
        },
    },
    {
        "name": "compact_snapshot",
        "description": "Fold events into a SHA-256 checksummed snapshot with compaction metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "up_to_version": {"type": "integer", "minimum": 0},
                "initial_state": {"type": "object"},
            },
            "required": ["events"],
        },
    },
]


def _checksum(obj: Any) -> str:
    canonical = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _apply_event(current: dict[str, Any], ev: dict[str, Any]) -> None:
    op = str(ev.get("op", "set")).strip().lower()
    if op not in _VALID_OPS:
        raise ValueError(f"unsupported event op '{op}', expected one of {_VALID_OPS}")
    key = str(ev.get("key", "")).strip()
    if op != "merge" and not key:
        raise ValueError(f"op '{op}' requires non-empty 'key'")
    if op == "set":
        current[key] = copy.deepcopy(ev.get("value"))
    elif op == "increment":
        base = current.get(key, 0)
        if isinstance(base, bool) or not isinstance(base, (int, float)):
            raise ValueError(f"cannot increment non-numeric field '{key}'")
        delta = ev.get("value", 1)
        if isinstance(delta, bool) or not isinstance(delta, (int, float)):
            raise ValueError(f"increment value for '{key}' must be numeric")
        current[key] = round(base + delta, 6) if isinstance(base, float) or isinstance(delta, float) else base + delta
    elif op == "delete":
        current.pop(key, None)
    elif op == "append":
        existing = current.get(key)
        if existing is None:
            current[key] = [copy.deepcopy(ev.get("value"))]
        elif isinstance(existing, list):
            existing.append(copy.deepcopy(ev.get("value")))
        else:
            raise ValueError(f"cannot append to non-list field '{key}'")
    elif op == "merge":
        patch = ev.get("value", {})
        if not isinstance(patch, dict):
            raise ValueError("merge op requires object 'value'")
        target = current.get(key) if key else current
        if key and not isinstance(target, dict):
            current[key] = {}
            target = current[key]
        target.update(copy.deepcopy(patch))


def _check_invariants(current: dict[str, Any], invariants: dict[str, Any] | None) -> list[str]:
    if not invariants:
        return []
    violations: list[str] = []
    for k in invariants.get("non_negative", []):
        if k in current and isinstance(current[k], (int, float)) and not isinstance(current[k], bool):
            if current[k] < 0:
                violations.append(f"non_negative violated on '{k}': {current[k]}")
    for k in invariants.get("required_keys", []):
        if k not in current or current[k] is None:
            violations.append(f"required_key missing: '{k}'")
    enums = invariants.get("enum", {})
    if isinstance(enums, dict):
        for k, allowed in enums.items():
            if k in current and isinstance(allowed, list) and current[k] not in allowed:
                violations.append(f"enum violated on '{k}': {current[k]!r} not in {allowed!r}")
    return violations


def replay_events(
    events: list[dict[str, Any]],
    initial_state: dict[str, Any] | None = None,
    base_version: int = 0,
    snapshot_every: int = 0,
    invariants: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Replay ordered domain events and record snapshots and invariant violations."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of objects")
    current = copy.deepcopy(initial_state) if isinstance(initial_state, dict) else {}
    last_ver = int(base_version)
    snapshots: list[dict[str, Any]] = []
    audit_log: list[dict[str, Any]] = []
    violations: list[dict[str, Any]] = []

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"event[{idx}] must be an object")
        ver = int(ev.get("version", last_ver + 1))
        if ver <= last_ver:
            raise ValueError(f"non-monotonic event version {ver} after {last_ver}")
        _apply_event(current, ev)
        last_ver = ver
        inv_errs = _check_invariants(current, invariants)
        for msg in inv_errs:
            violations.append({"version": ver, "message": msg})
        audit_log.append({
            "version": ver,
            "event_id": ev.get("id", f"ev_{ver}"),
            "op": str(ev.get("op", "set")).lower(),
            "key": ev.get("key"),
            "checksum": _checksum(current),
            "invariant_ok": len(inv_errs) == 0,
        })
        if snapshot_every > 0 and (idx + 1) % snapshot_every == 0:
            snapshots.append({"version": ver, "state": copy.deepcopy(current), "checksum": _checksum(current)})

    return {
        "version": last_ver,
        "events_applied": len(events),
        "checksum": _checksum(current),
        "state": current,
        "snapshots": snapshots,
        "invariant_violations": violations,
        "audit_log": audit_log,
    }


def time_travel_at(
    events: list[dict[str, Any]],
    target_version: int,
    snapshots: list[dict[str, Any]] | None = None,
    initial_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Reconstruct state at target_version using nearest prior snapshot plus delta events."""
    if target_version < 0:
        raise ValueError("target_version must be >= 0")
    base_state = copy.deepcopy(initial_state) if isinstance(initial_state, dict) else {}
    base_ver = 0
    used_snapshot: int | None = None

    for snap in sorted(snapshots or [], key=lambda s: int(s.get("version", 0))):
        sv = int(snap.get("version", 0))
        if sv <= target_version and sv >= base_ver and isinstance(snap.get("state"), dict):
            base_state = copy.deepcopy(snap["state"])
            base_ver = sv
            used_snapshot = sv

    delta = [
        ev for ev in sorted(events, key=lambda e: int(e.get("version", 0)))
        if base_ver < int(ev.get("version", 0)) <= target_version
    ]
    res = replay_events(delta, initial_state=base_state, base_version=base_ver)
    return {
        "target_version": target_version,
        "resolved_version": res["version"],
        "used_snapshot_version": used_snapshot,
        "delta_events_replayed": len(delta),
        "checksum": res["checksum"],
        "state": res["state"],
    }


def diff_revisions(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compute structural added, removed, and changed keys between two state dicts."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("before and after must be objects")
    added: dict[str, Any] = {}
    removed: dict[str, Any] = {}
    changed: dict[str, dict[str, Any]] = {}

    for k in sorted(set(before.keys()) | set(after.keys())):
        if k not in before:
            added[k] = copy.deepcopy(after[k])
        elif k not in after:
            removed[k] = copy.deepcopy(before[k])
        elif before[k] != after[k]:
            changed[k] = {"before": copy.deepcopy(before[k]), "after": copy.deepcopy(after[k])}

    return {
        "identical": not added and not removed and not changed,
        "change_count": len(added) + len(removed) + len(changed),
        "added": added,
        "removed": removed,
        "changed": changed,
    }


def verify_event_stream(
    events: list[dict[str, Any]],
    invariants: dict[str, Any] | None = None,
    base_version: int = 0,
) -> dict[str, Any]:
    """Check event stream for monotonic versions, gaps, duplicates, and invariants."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    errors: list[str] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    last_ver = int(base_version)
    gaps: list[dict[str, int]] = []

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            errors.append(f"event[{idx}] must be an object")
            continue
        eid = ev.get("id")
        if eid is not None:
            eid_s = str(eid)
            if eid_s in seen_ids:
                errors.append(f"duplicate event id: '{eid_s}'")
            seen_ids.add(eid_s)
        ver = int(ev.get("version", last_ver + 1))
        if ver <= last_ver:
            errors.append(f"non-monotonic version {ver} after {last_ver} at index {idx}")
        elif ver > last_ver + 1:
            gaps.append({"from": last_ver + 1, "to": ver - 1})
            warnings.append(f"version gap detected: {last_ver + 1}..{ver - 1}")
        last_ver = max(last_ver, ver)

    inv_violations: list[dict[str, Any]] = []
    if not errors and invariants:
        res = replay_events(events, base_version=base_version, invariants=invariants)
        inv_violations = res["invariant_violations"]

    return {
        "valid": len(errors) == 0 and len(inv_violations) == 0,
        "event_count": len(events),
        "final_version": last_ver,
        "gaps": gaps,
        "errors": errors,
        "warnings": warnings,
        "invariant_violations": inv_violations,
    }


def compact_snapshot(
    events: list[dict[str, Any]],
    up_to_version: int | None = None,
    initial_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fold events up to up_to_version into a checksummed snapshot with compaction stats."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    selected = (
        [e for e in events if int(e.get("version", 0)) <= up_to_version]
        if up_to_version is not None
        else list(events)
    )
    selected.sort(key=lambda e: int(e.get("version", 0)))
    res = replay_events(selected, initial_state=initial_state)
    raw_bytes = len(json.dumps(selected, ensure_ascii=False).encode("utf-8"))
    snap_bytes = len(json.dumps(res["state"], ensure_ascii=False).encode("utf-8"))
    ratio = round(snap_bytes / raw_bytes, 4) if raw_bytes > 0 else 0.0
    return {
        "version": res["version"],
        "checksum": res["checksum"],
        "compacted_events": len(selected),
        "raw_event_bytes": raw_bytes,
        "snapshot_bytes": snap_bytes,
        "size_ratio": ratio,
        "state": res["state"],
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "replay_events":
            result = replay_events(
                args["events"],
                initial_state=args.get("initial_state"),
                base_version=int(args.get("base_version", 0)),
                snapshot_every=int(args.get("snapshot_every", 0)),
                invariants=args.get("invariants"),
            )
        elif tool_name == "time_travel_at":
            result = time_travel_at(
                args["events"],
                target_version=int(args["target_version"]),
                snapshots=args.get("snapshots"),
                initial_state=args.get("initial_state"),
            )
        elif tool_name == "diff_revisions":
            result = diff_revisions(args["before"], args["after"])
        elif tool_name == "verify_event_stream":
            result = verify_event_stream(
                args["events"],
                invariants=args.get("invariants"),
                base_version=int(args.get("base_version", 0)),
            )
        elif tool_name == "compact_snapshot":
            result = compact_snapshot(
                args["events"],
                up_to_version=int(args["up_to_version"]) if args.get("up_to_version") is not None else None,
                initial_state=args.get("initial_state"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Event-sourced state replay simulator")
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
