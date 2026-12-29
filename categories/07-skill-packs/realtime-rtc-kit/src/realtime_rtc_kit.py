"""Offline real-time WebSocket, WebRTC, and SSE sync review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-realtime-rtc-kit"

_SLOW_POLICIES = {"drop_oldest", "disconnect_and_resync", "coalesce_state", "pause_source"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_reconnect_heartbeat",
        "description": "Audit ping/pong heartbeat cadence, timeouts, backoff, and jitter.",
        "input_schema": {
            "type": "object",
            "properties": {
                "heartbeat_interval_sec": {"type": "number"},
                "pong_timeout_sec": {"type": "number"},
                "exponential_backoff": {"type": "boolean"},
                "random_jitter": {"type": "boolean"},
                "graceful_reconnect_hint": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_gap_recovery",
        "description": "Audit monotonic seq IDs, replay buffer window, snapshot fallback, and dedup.",
        "input_schema": {
            "type": "object",
            "properties": {
                "monotonic_seq_ids": {"type": "boolean"},
                "resume_cursor_supported": {"type": "boolean"},
                "replay_buffer_sec": {"type": "integer"},
                "snapshot_fallback": {"type": "boolean"},
                "client_dedup_enabled": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_backpressure_and_fanout",
        "description": "Audit slow-consumer buffer caps, eviction policy, presence throttling, and room caps.",
        "input_schema": {
            "type": "object",
            "properties": {
                "send_buffer_capped": {"type": "boolean"},
                "slow_consumer_policy": {"type": "string"},
                "presence_throttled": {"type": "boolean"},
                "max_room_subscribers": {"type": "integer"},
            },
            "required": [],
        },
    },
    {
        "name": "estimate_fanout_bandwidth",
        "description": "Estimate outbound fanout throughput (MB/s) and hourly GB egress.",
        "input_schema": {
            "type": "object",
            "properties": {
                "messages_per_sec": {"type": "number"},
                "avg_subscribers_per_msg": {"type": "number"},
                "avg_payload_bytes": {"type": "number"},
                "framing_overhead_bytes": {"type": "number"},
            },
            "required": ["messages_per_sec", "avg_subscribers_per_msg", "avg_payload_bytes"],
        },
    },
    {
        "name": "render_realtime_review",
        "description": "Render a Markdown real-time WebSocket/WebRTC/SSE sync review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "service_name": {"type": "string"},
                "reconnect": {"type": "object"},
                "recovery": {"type": "object"},
                "fanout": {"type": "object"},
                "bandwidth": {"type": "object"},
            },
            "required": ["service_name"],
        },
    },
]


def _audit_reconnect_heartbeat(args: dict[str, Any]) -> dict[str, Any]:
    hb_sec = float(args.get("heartbeat_interval_sec", 0.0))
    pong_sec = float(args.get("pong_timeout_sec", 0.0))
    backoff = bool(args.get("exponential_backoff", False))
    jitter = bool(args.get("random_jitter", False))
    graceful = bool(args.get("graceful_reconnect_hint", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if hb_sec <= 0 or hb_sec > 60:
        warnings.append(f"Set heartbeat_interval_sec within 10-45s (found {hb_sec}s) to detect silent half-open sockets.")
    if pong_sec <= 0 or pong_sec >= max(hb_sec, 1.0):
        warnings.append(f"Set positive pong_timeout_sec shorter than heartbeat interval (found {pong_sec}s).")
    if not backoff or not jitter:
        blockers.append("Client reconnect must combine exponential backoff with random jitter to prevent reconnect storms.")
    if not graceful:
        warnings.append("Send graceful reconnect/drain notice during server deploys to stagger client churn.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "heartbeat_interval_sec": hb_sec, "pong_timeout_sec": pong_sec, "blockers": blockers, "warnings": warnings}


def _audit_gap_recovery(args: dict[str, Any]) -> dict[str, Any]:
    seq = bool(args.get("monotonic_seq_ids", False))
    resume = bool(args.get("resume_cursor_supported", False))
    buf_sec = int(args.get("replay_buffer_sec", 0))
    snap = bool(args.get("snapshot_fallback", False))
    dedup = bool(args.get("client_dedup_enabled", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not seq:
        blockers.append("Emit monotonic sequence IDs per stream so clients can detect gaps.")
    if not resume:
        blockers.append("Support resume cursor (e.g., Last-Event-ID or seq offset) on reconnect.")
    if buf_sec < 30:
        warnings.append(f"Replay buffer ({buf_sec}s) < 30s may miss brief mobile network blips.")
    if not snap:
        warnings.append("Provide full state snapshot fallback when client cursor falls behind replay window.")
    if not dedup:
        warnings.append("Deduplicate replayed events on the client using seq/event ID.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "replay_buffer_sec": buf_sec, "blockers": blockers, "warnings": warnings}


def _audit_backpressure_and_fanout(args: dict[str, Any]) -> dict[str, Any]:
    capped = bool(args.get("send_buffer_capped", False))
    policy = str(args.get("slow_consumer_policy", "")).strip().lower()
    throttled = bool(args.get("presence_throttled", False))
    max_room = int(args.get("max_room_subscribers", 0))

    blockers: list[str] = []
    warnings: list[str] = []

    if not capped:
        blockers.append("Cap per-client outbound send buffers to avoid OOM from slow consumers.")
    if policy not in _SLOW_POLICIES:
        blockers.append(f"Specify slow_consumer_policy from {sorted(_SLOW_POLICIES)}.")
    if not throttled:
        warnings.append("Throttle/debounce presence broadcasts to curb O(N^2) fanout spikes.")
    if max_room <= 0:
        warnings.append("Enforce a max_room_subscribers ceiling or shard oversized channels.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "slow_consumer_policy": policy or "none", "max_room_subscribers": max_room, "blockers": blockers, "warnings": warnings}


def _estimate_fanout_bandwidth(args: dict[str, Any]) -> dict[str, Any]:
    mps = float(args.get("messages_per_sec", 0))
    subs = float(args.get("avg_subscribers_per_msg", 0))
    payload = float(args.get("avg_payload_bytes", 0))
    framing = float(args.get("framing_overhead_bytes", 16.0))
    if mps <= 0 or subs <= 0 or payload <= 0 or framing < 0:
        raise ValueError("invalid fanout bandwidth inputs")

    deliveries_s = mps * subs
    mb_s = (deliveries_s * (payload + framing)) / (1024.0 * 1024.0)
    gb_hr = (mb_s * 3600.0) / 1024.0
    return {
        "outbound_deliveries_per_sec": round(deliveries_s, 1),
        "egress_mb_per_sec": round(mb_s, 3),
        "egress_gb_per_hour": round(gb_hr, 2),
    }


def _render_realtime_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("service_name", "")).strip()
    if not name:
        raise ValueError("service_name is required")

    sections: list[str] = [f"# Real-Time Sync & RTC Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("reconnect"), dict):
        r = _audit_reconnect_heartbeat(args["reconnect"])
        statuses.append(r["status"])
        sections.extend(["## 1. Reconnect & Heartbeats", f"- Status: **{r['status']}** (hb `{r['heartbeat_interval_sec']}s`)", ""])
    if isinstance(args.get("recovery"), dict):
        r = _audit_gap_recovery(args["recovery"])
        statuses.append(r["status"])
        sections.extend(["## 2. Gap Recovery", f"- Status: **{r['status']}** (buffer `{r['replay_buffer_sec']}s`)", ""])
    if isinstance(args.get("fanout"), dict):
        r = _audit_backpressure_and_fanout(args["fanout"])
        statuses.append(r["status"])
        sections.extend(["## 3. Backpressure & Presence Fanout", f"- Status: **{r['status']}** (policy `{r['slow_consumer_policy']}`)", ""])
    if isinstance(args.get("bandwidth"), dict):
        b = _estimate_fanout_bandwidth(args["bandwidth"])
        sections.extend(["## 4. Fanout Bandwidth", f"- Egress: `{b['egress_mb_per_sec']} MB/s` (`{b['egress_gb_per_hour']} GB/hr`)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "service_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_reconnect_heartbeat": _audit_reconnect_heartbeat,
    "audit_gap_recovery": _audit_gap_recovery,
    "audit_backpressure_and_fanout": _audit_backpressure_and_fanout,
    "estimate_fanout_bandwidth": _estimate_fanout_bandwidth,
    "render_realtime_review": _render_realtime_review,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="realtime-rtc-kit")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
