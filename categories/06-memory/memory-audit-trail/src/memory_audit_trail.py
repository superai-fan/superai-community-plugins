"""Pure-stdlib append-only memory mutation ledger with SHA-256 hash chaining."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

PLUGIN_ID = "superai-memory-audit-trail"

_VALID_ACTIONS = frozenset({"insert", "update", "delete", "pin", "unpin"})
_GENESIS_HASH = "0" * 64

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "append_events",
        "description": "Append mutation events to an optional existing ledger and link them via SHA-256 hash chain.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "ledger": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events"],
        },
    },
    {
        "name": "verify_chain",
        "description": "Verify SHA-256 hash-chain continuity and pinpoint tampered or reordered entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["ledger"],
        },
    },
    {
        "name": "reconstruct_state",
        "description": "Replay ledger events up to at_seq or at_timestamp to reconstruct point-in-time memory state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger": {"type": "array", "items": {"type": "object"}},
                "at_seq": {"type": "integer"},
                "at_timestamp": {"type": "string"},
            },
            "required": ["ledger"],
        },
    },
    {
        "name": "detect_churn",
        "description": "Detect keys or actors exceeding mutation burst thresholds inside a sliding window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger": {"type": "array", "items": {"type": "object"}},
                "window_minutes": {"type": "number"},
                "burst_threshold": {"type": "integer"},
            },
            "required": ["ledger"],
        },
    },
    {
        "name": "summarize_ledger",
        "description": "Summarize ledger length, head hash, action breakdown, actor counts, and active pinned keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["ledger"],
        },
    },
]


def _parse_ts(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    raise ValueError(f"Invalid timestamp: {value!r}")


def _entry_digest(entry: dict[str, Any]) -> str:
    payload = {
        "seq": entry["seq"],
        "action": entry["action"],
        "key": entry["key"],
        "value": entry.get("value"),
        "actor": entry["actor"],
        "reason": entry["reason"],
        "timestamp": entry["timestamp"],
        "prev_hash": entry["prev_hash"],
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def append_events(
    events: list[dict[str, Any]],
    ledger: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Append mutation events to an append-only SHA-256 hash-chained ledger."""
    if not isinstance(events, list):
        raise ValueError("events must be a list")
    chain = copy.deepcopy(ledger) if ledger else []
    if not isinstance(chain, list):
        raise ValueError("ledger must be a list")
    if chain:
        check = verify_chain(chain)
        if not check["valid"]:
            raise ValueError(f"Existing ledger failed integrity check at seq {check['first_bad_seq']}")
        prev_hash = chain[-1]["hash"]
        next_seq = int(chain[-1]["seq"]) + 1
    else:
        prev_hash = _GENESIS_HASH
        next_seq = 1

    appended = 0
    for idx, raw in enumerate(events):
        if not isinstance(raw, dict):
            raise ValueError(f"Event {idx} must be an object")
        action = str(raw.get("action", "")).strip().lower()
        if action not in _VALID_ACTIONS:
            raise ValueError(f"Event {idx} invalid action {action!r}")
        key = str(raw.get("key", "")).strip()
        if not key:
            raise ValueError(f"Event {idx} requires non-empty key")
        ts_dt = _parse_ts(raw.get("timestamp"))
        record: dict[str, Any] = {
            "seq": next_seq,
            "action": action,
            "key": key,
            "value": copy.deepcopy(raw.get("value")),
            "actor": str(raw.get("actor", "system") or "system").strip(),
            "reason": str(raw.get("reason", "") or "").strip(),
            "timestamp": ts_dt.isoformat() if ts_dt else "",
            "prev_hash": prev_hash,
        }
        record["hash"] = _entry_digest(record)
        chain.append(record)
        prev_hash = record["hash"]
        next_seq += 1
        appended += 1

    return {
        "appended_count": appended,
        "total_entries": len(chain),
        "head_hash": prev_hash,
        "ledger": chain,
    }


def verify_chain(ledger: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify sequence continuity, prev_hash links, and SHA-256 digests."""
    if not isinstance(ledger, list):
        raise ValueError("ledger must be a list")
    expected_prev = _GENESIS_HASH
    expected_seq = 1
    errors: list[dict[str, Any]] = []
    for idx, entry in enumerate(ledger):
        if not isinstance(entry, dict):
            errors.append({"index": idx, "seq": None, "error": "Entry must be an object"})
            break
        seq = entry.get("seq")
        if seq != expected_seq:
            errors.append({"index": idx, "seq": seq, "error": f"Expected seq {expected_seq}, got {seq}"})
            break
        if entry.get("prev_hash") != expected_prev:
            errors.append({"index": idx, "seq": seq, "error": "prev_hash mismatch"})
            break
        try:
            computed = _entry_digest(entry)
        except KeyError as exc:
            errors.append({"index": idx, "seq": seq, "error": f"Missing required field: {exc}"})
            break
        if entry.get("hash") != computed:
            errors.append({"index": idx, "seq": seq, "error": "entry hash mismatch (tampered)"})
            break
        expected_prev = computed
        expected_seq += 1

    return {
        "valid": len(errors) == 0,
        "checked_entries": len(ledger) if not errors else errors[0]["index"],
        "head_hash": expected_prev if ledger else _GENESIS_HASH,
        "first_bad_seq": errors[0]["seq"] if errors else None,
        "errors": errors,
    }


def reconstruct_state(
    ledger: list[dict[str, Any]],
    at_seq: int | None = None,
    at_timestamp: str | None = None,
) -> dict[str, Any]:
    """Replay ledger mutations up to at_seq or at_timestamp to rebuild memory state."""
    check = verify_chain(ledger)
    if not check["valid"]:
        raise ValueError(f"Cannot reconstruct from tampered ledger (seq {check['first_bad_seq']})")
    cutoff_dt = _parse_ts(at_timestamp) if at_timestamp else None

    state: dict[str, Any] = {}
    pinned: set[str] = set()
    last_seq = 0
    replayed = 0
    for entry in ledger:
        if at_seq is not None and entry["seq"] > at_seq:
            break
        if cutoff_dt is not None and entry.get("timestamp"):
            e_dt = _parse_ts(entry["timestamp"])
            if e_dt is not None and e_dt > cutoff_dt:
                break
        key = entry["key"]
        act = entry["action"]
        if act in ("insert", "update"):
            state[key] = copy.deepcopy(entry.get("value"))
        elif act == "delete":
            state.pop(key, None)
            pinned.discard(key)
        elif act == "pin":
            if key in state:
                pinned.add(key)
        elif act == "unpin":
            pinned.discard(key)
        last_seq = entry["seq"]
        replayed += 1

    return {
        "replayed_events": replayed,
        "at_seq": last_seq,
        "active_key_count": len(state),
        "pinned_keys": sorted(pinned),
        "state": dict(sorted(state.items())),
    }


def detect_churn(
    ledger: list[dict[str, Any]],
    window_minutes: float = 30.0,
    burst_threshold: int = 3,
) -> dict[str, Any]:
    """Identify keys and actors with excessive mutation bursts within window_minutes."""
    if window_minutes <= 0 or burst_threshold < 2:
        raise ValueError("window_minutes must be > 0 and burst_threshold >= 2")
    by_key: dict[str, list[datetime]] = defaultdict(list)
    by_actor: dict[str, list[datetime]] = defaultdict(list)
    for entry in ledger:
        dt = _parse_ts(entry.get("timestamp"))
        if dt is None:
            continue
        by_key[str(entry["key"])].append(dt)
        by_actor[str(entry["actor"])].append(dt)

    def find_bursts(grouped: dict[str, list[datetime]], label: str) -> list[dict[str, Any]]:
        alerts = []
        win_sec = window_minutes * 60.0
        for name, times in sorted(grouped.items()):
            times.sort()
            left = 0
            best = 0
            for right in range(len(times)):
                while (times[right] - times[left]).total_seconds() > win_sec:
                    left += 1
                span = right - left + 1
                if span > best:
                    best = span
            if best >= burst_threshold:
                alerts.append({label: name, "max_events_in_window": best, "total_events": len(times)})
        return alerts

    key_bursts = find_bursts(by_key, "key")
    actor_bursts = find_bursts(by_actor, "actor")
    return {
        "window_minutes": window_minutes,
        "burst_threshold": burst_threshold,
        "key_burst_count": len(key_bursts),
        "actor_burst_count": len(actor_bursts),
        "key_bursts": key_bursts,
        "actor_bursts": actor_bursts,
    }


def summarize_ledger(ledger: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize event counts, integrity status, actors, and active state metrics."""
    check = verify_chain(ledger)
    actions = Counter(str(e.get("action", "unknown")) for e in ledger)
    actors = Counter(str(e.get("actor", "unknown")) for e in ledger)
    state_info = reconstruct_state(ledger) if check["valid"] else {"active_key_count": None, "pinned_keys": []}
    return {
        "total_entries": len(ledger),
        "chain_valid": check["valid"],
        "head_hash": check["head_hash"],
        "counts_by_action": dict(sorted(actions.items())),
        "counts_by_actor": dict(sorted(actors.items())),
        "active_key_count": state_info["active_key_count"],
        "pinned_key_count": len(state_info["pinned_keys"]),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "append_events":
            result = append_events(args["events"], ledger=args.get("ledger"))
        elif tool_name == "verify_chain":
            result = verify_chain(args["ledger"])
        elif tool_name == "reconstruct_state":
            result = reconstruct_state(
                args["ledger"],
                at_seq=int(args["at_seq"]) if args.get("at_seq") is not None else None,
                at_timestamp=args.get("at_timestamp"),
            )
        elif tool_name == "detect_churn":
            result = detect_churn(
                args["ledger"],
                window_minutes=float(args.get("window_minutes", 30.0)),
                burst_threshold=int(args.get("burst_threshold", 3)),
            )
        elif tool_name == "summarize_ledger":
            result = summarize_ledger(args["ledger"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Append-only memory audit trail")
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
