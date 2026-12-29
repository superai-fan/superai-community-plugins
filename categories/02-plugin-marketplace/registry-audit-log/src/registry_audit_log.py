"""Append-only plugin registry publish/yank/transfer ledger verifier.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-registry-audit-log"

_GENESIS_HASH = "0" * 64
_VALID_EVENTS = frozenset({"publish", "yank", "unyank", "transfer", "deprecate"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "append_ledger_events",
        "description": "Append registry lifecycle events onto a SHA-256 hash-chained append-only ledger.",
        "inputSchema": {
            "type": "object",
            "required": ["events"],
            "properties": {
                "ledger": {"type": "array"},
                "events": {"type": "array"},
            },
        },
    },
    {
        "name": "verify_hash_chain",
        "description": "Verify SHA-256 hash-chain links, sequence numbers, and timestamp monotonicity.",
        "inputSchema": {
            "type": "object",
            "required": ["ledger"],
            "properties": {
                "ledger": {"type": "array"},
                "check_timestamps": {"type": "boolean"},
            },
        },
    },
    {
        "name": "detect_suspicious_activity",
        "description": "Detect mass-yank bursts, rapid ownership jumps, and post-transfer publish spikes.",
        "inputSchema": {
            "type": "object",
            "required": ["ledger"],
            "properties": {
                "ledger": {"type": "array"},
                "yank_burst_threshold": {"type": "integer"},
                "yank_window_minutes": {"type": "integer"},
                "transfer_jump_days": {"type": "integer"},
                "post_transfer_publish_hours": {"type": "integer"},
            },
        },
    },
    {
        "name": "replay_ledger_state",
        "description": "Replay ledger entries up to an optional timestamp or sequence number.",
        "inputSchema": {
            "type": "object",
            "required": ["ledger"],
            "properties": {
                "ledger": {"type": "array"},
                "as_of": {"type": "string"},
                "max_seq": {"type": "integer"},
            },
        },
    },
    {
        "name": "render_audit_summary",
        "description": "Render a Markdown audit summary covering chain integrity, alerts, and state.",
        "inputSchema": {
            "type": "object",
            "required": ["ledger"],
            "properties": {
                "ledger": {"type": "array"},
                "title": {"type": "string"},
                "yank_burst_threshold": {"type": "integer"},
            },
        },
    },
]


def _parse_ts(raw: Any) -> datetime:
    if raw is None or not str(raw).strip():
        raise ValueError("Missing required ISO timestamp.")
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"Invalid ISO timestamp: {raw!r}")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _canonical_hash(entry_body: dict[str, Any]) -> str:
    payload = json.dumps(entry_body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _normalize_event(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Each event must be an object.")
    kind = str(raw.get("event") or "").strip().lower()
    if kind not in _VALID_EVENTS:
        raise ValueError(f"Unsupported event type: {kind!r}")
    plugin_id = str(raw.get("plugin_id") or "").strip()
    actor = str(raw.get("actor") or "").strip()
    if not plugin_id or not actor:
        raise ValueError("Each event requires non-empty 'plugin_id' and 'actor'.")
    ts = _parse_ts(raw.get("timestamp")).isoformat().replace("+00:00", "Z")
    event_data: dict[str, Any] = {
        "event": kind,
        "plugin_id": plugin_id,
        "actor": actor,
        "timestamp": ts,
    }
    if raw.get("version") is not None:
        event_data["version"] = str(raw["version"]).strip()
    if raw.get("new_owner") is not None:
        event_data["new_owner"] = str(raw["new_owner"]).strip()
    if raw.get("reason") is not None:
        event_data["reason"] = str(raw["reason"]).strip()
    return event_data


def _tool_append_ledger_events(args: dict[str, Any]) -> dict[str, Any]:
    existing = list(args.get("ledger") or [])
    events = list(args.get("events") or [])
    if not isinstance(existing, list) or not isinstance(events, list):
        raise ValueError("'ledger' and 'events' must be lists.")
    ledger = [dict(item) for item in existing]
    if ledger:
        prev_hash = str(ledger[-1].get("hash") or "")
        next_seq = int(ledger[-1].get("seq", len(ledger))) + 1
    else:
        prev_hash = _GENESIS_HASH
        next_seq = 1

    appended: list[dict[str, Any]] = []
    for raw_ev in events:
        body = _normalize_event(raw_ev)
        body["seq"] = next_seq
        body["prev_hash"] = prev_hash
        digest = _canonical_hash(body)
        record = dict(body)
        record["hash"] = digest
        ledger.append(record)
        appended.append(record)
        prev_hash = digest
        next_seq += 1

    return {
        "ledger": ledger,
        "appended_count": len(appended),
        "head_hash": ledger[-1]["hash"] if ledger else _GENESIS_HASH,
        "total_entries": len(ledger),
    }


def _tool_verify_hash_chain(args: dict[str, Any]) -> dict[str, Any]:
    ledger = args.get("ledger")
    if not isinstance(ledger, list):
        raise ValueError("'ledger' must be a list.")
    check_ts = bool(args.get("check_timestamps", True))
    issues: list[dict[str, Any]] = []
    expected_prev = _GENESIS_HASH
    prev_ts: datetime | None = None

    for idx, entry in enumerate(ledger):
        if not isinstance(entry, dict):
            issues.append({"index": idx, "seq": None, "issue": "entry_not_object"})
            continue
        seq = entry.get("seq")
        if seq != idx + 1:
            issues.append({"index": idx, "seq": seq, "issue": "sequence_gap", "expected": idx + 1})
        actual_prev = str(entry.get("prev_hash") or "")
        if actual_prev != expected_prev:
            issues.append({"index": idx, "seq": seq, "issue": "prev_hash_mismatch"})
        body = {k: v for k, v in entry.items() if k != "hash"}
        expected_hash = _canonical_hash(body)
        actual_hash = str(entry.get("hash") or "")
        if actual_hash != expected_hash:
            issues.append({"index": idx, "seq": seq, "issue": "hash_mismatch"})
        if check_ts:
            try:
                curr_ts = _parse_ts(entry.get("timestamp"))
                if prev_ts is not None and curr_ts < prev_ts:
                    issues.append({"index": idx, "seq": seq, "issue": "timestamp_regression"})
                prev_ts = curr_ts
            except ValueError:
                issues.append({"index": idx, "seq": seq, "issue": "invalid_timestamp"})
        expected_prev = actual_hash

    return {
        "valid": len(issues) == 0,
        "checked_entries": len(ledger),
        "head_hash": ledger[-1].get("hash") if ledger and isinstance(ledger[-1], dict) else _GENESIS_HASH,
        "issues": issues,
    }


def _tool_detect_suspicious_activity(args: dict[str, Any]) -> dict[str, Any]:
    ledger = args.get("ledger")
    if not isinstance(ledger, list):
        raise ValueError("'ledger' must be a list.")
    yank_threshold = max(2, int(args.get("yank_burst_threshold", 3)))
    yank_window_min = max(1, int(args.get("yank_window_minutes", 60)))
    transfer_jump_days = max(1, int(args.get("transfer_jump_days", 14)))
    post_transfer_hours = max(1, int(args.get("post_transfer_publish_hours", 24)))

    alerts: list[dict[str, Any]] = []
    yanks_by_actor: dict[str, list[tuple[datetime, dict[str, Any]]]] = {}
    transfers_by_plugin: dict[str, list[tuple[datetime, dict[str, Any]]]] = {}

    for entry in ledger:
        if not isinstance(entry, dict):
            continue
        kind = str(entry.get("event") or "").lower()
        pid = str(entry.get("plugin_id") or "")
        actor = str(entry.get("actor") or "")
        ts = _parse_ts(entry.get("timestamp"))

        if kind == "yank":
            bucket = yanks_by_actor.setdefault(actor, [])
            bucket.append((ts, entry))
            window_items = [pair for pair in bucket if (ts - pair[0]).total_seconds() <= yank_window_min * 60]
            if len(window_items) >= yank_threshold:
                alerts.append(
                    {
                        "type": "mass_yank_burst",
                        "severity": "high",
                        "actor": actor,
                        "count": len(window_items),
                        "window_minutes": yank_window_min,
                        "seqs": [pair[1].get("seq") for pair in window_items],
                    }
                )
        elif kind == "transfer":
            t_list = transfers_by_plugin.setdefault(pid, [])
            if t_list:
                prev_ts, prev_entry = t_list[-1]
                if (ts - prev_ts).total_seconds() <= transfer_jump_days * 86400:
                    alerts.append(
                        {
                            "type": "rapid_ownership_jump",
                            "severity": "high",
                            "plugin_id": pid,
                            "from_seq": prev_entry.get("seq"),
                            "to_seq": entry.get("seq"),
                            "new_owner": entry.get("new_owner"),
                        }
                    )
            t_list.append((ts, entry))
        elif kind == "publish":
            t_list = transfers_by_plugin.get(pid)
            if t_list:
                last_ts, last_tr = t_list[-1]
                delta_hours = (ts - last_ts).total_seconds() / 3600.0
                if 0 <= delta_hours <= post_transfer_hours:
                    alerts.append(
                        {
                            "type": "post_transfer_publish",
                            "severity": "medium",
                            "plugin_id": pid,
                            "actor": actor,
                            "version": entry.get("version"),
                            "hours_after_transfer": round(delta_hours, 2),
                            "transfer_seq": last_tr.get("seq"),
                            "publish_seq": entry.get("seq"),
                        }
                    )

    return {
        "alerts": alerts,
        "summary": {
            "entries_scanned": len(ledger),
            "alert_count": len(alerts),
            "mass_yank_alerts": sum(1 for a in alerts if a["type"] == "mass_yank_burst"),
            "ownership_jump_alerts": sum(1 for a in alerts if a["type"] == "rapid_ownership_jump"),
            "post_transfer_publish_alerts": sum(1 for a in alerts if a["type"] == "post_transfer_publish"),
        },
    }


def _tool_replay_ledger_state(args: dict[str, Any]) -> dict[str, Any]:
    ledger = args.get("ledger")
    if not isinstance(ledger, list):
        raise ValueError("'ledger' must be a list.")
    as_of_dt = _parse_ts(args["as_of"]) if args.get("as_of") else None
    max_seq = int(args["max_seq"]) if args.get("max_seq") is not None else None

    plugins: dict[str, dict[str, Any]] = {}
    replayed = 0
    for entry in ledger:
        if not isinstance(entry, dict):
            continue
        seq = int(entry.get("seq", 0))
        if max_seq is not None and seq > max_seq:
            continue
        ts = _parse_ts(entry.get("timestamp"))
        if as_of_dt is not None and ts > as_of_dt:
            continue
        replayed += 1
        pid = str(entry.get("plugin_id") or "")
        state = plugins.setdefault(
            pid,
            {"owner": entry.get("actor"), "active_versions": [], "yanked_versions": [], "deprecated": False},
        )
        kind = str(entry.get("event") or "").lower()
        ver = str(entry.get("version") or "").strip()
        if kind == "publish" and ver:
            if ver not in state["active_versions"]:
                state["active_versions"].append(ver)
            if ver in state["yanked_versions"]:
                state["yanked_versions"].remove(ver)
        elif kind == "yank" and ver:
            if ver in state["active_versions"]:
                state["active_versions"].remove(ver)
            if ver not in state["yanked_versions"]:
                state["yanked_versions"].append(ver)
        elif kind == "unyank" and ver:
            if ver in state["yanked_versions"]:
                state["yanked_versions"].remove(ver)
            if ver not in state["active_versions"]:
                state["active_versions"].append(ver)
        elif kind == "transfer" and entry.get("new_owner"):
            state["owner"] = str(entry["new_owner"]).strip()
        elif kind == "deprecate":
            state["deprecated"] = True

    return {
        "replayed_events": replayed,
        "plugins": dict(sorted(plugins.items())),
        "plugin_count": len(plugins),
    }


def _tool_render_audit_summary(args: dict[str, Any]) -> dict[str, Any]:
    integrity = _tool_verify_hash_chain(args)
    anomalies = _tool_detect_suspicious_activity(args)
    state = _tool_replay_ledger_state(args)
    title = str(args.get("title") or "Registry Audit Ledger Summary").strip()
    status = "VALID" if integrity["valid"] else "TAMPERED"
    lines = [
        f"# {title}",
        "",
        f"- Hash Chain Status: **{status}** ({integrity['checked_entries']} entries)",
        f"- Head Hash: `{integrity['head_hash'][:16]}...`",
        f"- Tracked Plugins: **{state['plugin_count']}** | Suspicious Alerts: **{anomalies['summary']['alert_count']}**",
        "",
        "## Integrity Issues",
        "",
    ]
    if integrity["issues"]:
        for issue in integrity["issues"]:
            lines.append(f"- Entry index `{issue['index']}` (seq `{issue['seq']}`): `{issue['issue']}`")
    else:
        lines.append("- No hash-chain or sequence integrity issues detected.")
    lines.extend(["", "## Suspicious Activity Alerts", ""])
    if anomalies["alerts"]:
        for alert in anomalies["alerts"]:
            lines.append(f"- [{alert['severity'].upper()}] `{alert['type']}`")
    else:
        lines.append("- No suspicious activity detected.")
    return {
        "markdown": "\n".join(lines) + "\n",
        "valid": integrity["valid"],
        "alert_count": anomalies["summary"]["alert_count"],
    }


_DISPATCH = {
    "append_ledger_events": _tool_append_ledger_events,
    "verify_hash_chain": _tool_verify_hash_chain,
    "detect_suspicious_activity": _tool_detect_suspicious_activity,
    "replay_ledger_state": _tool_replay_ledger_state,
    "render_audit_summary": _tool_render_audit_summary,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="registry-audit-log")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
