"""Cross-device push notification collapse-key and deduplication simulator (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-push-dedup"

_GENERIC_KEYS = frozenset({"all", "default", "global", "notif", "notification", "alert", "*"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_push_fanout",
        "description": "Simulate push delivery across devices with collapse keys, read state, and DND rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "devices": {"type": "array", "items": {"type": "object"}},
                "events": {"type": "array", "items": {"type": "object"}},
                "active_only": {"type": "boolean"},
                "max_inactive_min": {"type": "number"},
            },
            "required": ["devices", "events"],
        },
    },
    {
        "name": "audit_collapse_keys",
        "description": "Audit notification event specs for missing, generic, or long-TTL collapse keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "templates": {"type": "array", "items": {"type": "object"}},
                "max_ttl_s": {"type": "integer"},
            },
            "required": ["templates"],
        },
    },
    {
        "name": "rank_active_devices",
        "description": "Rank user devices by foreground status, recency, and DND state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "devices": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["devices"],
        },
    },
    {
        "name": "compute_fanout_savings",
        "description": "Compare naive broadcast-all vs collapsed active-device push counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "devices": {"type": "array", "items": {"type": "object"}},
                "events": {"type": "array", "items": {"type": "object"}},
                "max_inactive_min": {"type": "number"},
            },
            "required": ["devices", "events"],
        },
    },
]


def rank_active_devices(devices: list[dict[str, Any]]) -> dict[str, Any]:
    """Score and rank devices to determine primary push delivery targets."""
    if not isinstance(devices, list):
        raise ValueError("devices must be a list")
    ranked: list[dict[str, Any]] = []
    for idx, dev in enumerate(devices):
        if not isinstance(dev, dict) or not dev.get("device_id"):
            raise ValueError(f"devices[{idx}] must include device_id")
        did = str(dev["device_id"]).strip()
        fg = bool(dev.get("foreground", False))
        dnd = bool(dev.get("dnd", False))
        last_seen = max(0.0, float(dev.get("last_seen_min_ago", 60.0)))
        score = 100.0 if fg else max(0.0, 70.0 - last_seen * 0.5)
        if dnd:
            score *= 0.3
        ranked.append({
            "device_id": did,
            "platform": str(dev.get("platform") or "unknown").lower(),
            "foreground": fg,
            "dnd": dnd,
            "last_seen_min_ago": last_seen,
            "priority_score": round(score, 2),
        })
    ranked.sort(key=lambda d: d["priority_score"], reverse=True)
    return {
        "plugin_id": PLUGIN_ID,
        "device_count": len(ranked),
        "primary_device_id": ranked[0]["device_id"] if ranked else None,
        "ranked_devices": ranked,
    }


def simulate_push_fanout(
    devices: list[dict[str, Any]],
    events: list[dict[str, Any]],
    active_only: bool = False,
    max_inactive_min: float = 120.0,
) -> dict[str, Any]:
    """Simulate multi-device push delivery with collapse replacement and suppression."""
    if not isinstance(devices, list) or not isinstance(events, list):
        raise ValueError("devices and events must be lists")
    if max_inactive_min < 0:
        raise ValueError("max_inactive_min must be >= 0")

    ranked = rank_active_devices(devices)["ranked_devices"]
    device_state: dict[str, dict[str, Any]] = {
        d["device_id"]: {"pending_collapse": set(), "meta": d} for d in ranked
    }
    counts = {
        "delivered": 0,
        "collapsed_replaced": 0,
        "suppressed_already_read": 0,
        "suppressed_inactive": 0,
        "deferred_dnd": 0,
    }
    log: list[dict[str, str]] = []

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be an object")
        eid = str(ev.get("event_id") or f"ev-{idx + 1}")
        ckey = str(ev.get("collapse_key") or "").strip()
        already_read = bool(ev.get("already_read", False))
        urgent = str(ev.get("priority") or "normal").lower() == "high"

        targets = [ranked[0]] if (active_only and ranked) else ranked
        for dev in targets:
            did = dev["device_id"]
            if already_read:
                counts["suppressed_already_read"] += 1
                log.append({"event_id": eid, "device_id": did, "outcome": "suppressed_already_read"})
                continue
            if not dev["foreground"] and dev["last_seen_min_ago"] > max_inactive_min and not urgent:
                counts["suppressed_inactive"] += 1
                log.append({"event_id": eid, "device_id": did, "outcome": "suppressed_inactive"})
                continue
            if dev["dnd"] and not urgent:
                counts["deferred_dnd"] += 1
                log.append({"event_id": eid, "device_id": did, "outcome": "deferred_dnd"})
                continue
            pending_keys = device_state[did]["pending_collapse"]
            if ckey and ckey in pending_keys:
                counts["collapsed_replaced"] += 1
                log.append({"event_id": eid, "device_id": did, "outcome": "collapsed_replaced"})
                continue
            if ckey:
                pending_keys.add(ckey)
            counts["delivered"] += 1
            log.append({"event_id": eid, "device_id": did, "outcome": "delivered"})

    naive_total = len(devices) * len(events)
    avoided = max(0, naive_total - counts["delivered"])
    reduction_pct = round((avoided / naive_total) * 100.0, 2) if naive_total > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "naive_broadcast_count": naive_total,
        "delivered_count": counts["delivered"],
        "reduction_pct": reduction_pct,
        "counts": counts,
        "delivery_log": log,
    }


def audit_collapse_keys(templates: list[dict[str, Any]], max_ttl_s: int = 86400) -> dict[str, Any]:
    """Audit push templates for missing, overly generic, or long-TTL collapse keys."""
    if not isinstance(templates, list) or max_ttl_s < 1:
        raise ValueError("templates must be a list and max_ttl_s >= 1")
    findings: list[dict[str, str]] = []
    for idx, tpl in enumerate(templates):
        if not isinstance(tpl, dict) or not tpl.get("id"):
            raise ValueError(f"templates[{idx}] must include id")
        tid = str(tpl["id"]).strip()
        replaceable = bool(tpl.get("replaceable", True))
        ckey = str(tpl.get("collapse_key") or "").strip()
        ttl_s = int(tpl.get("ttl_s", 3600))
        if replaceable and not ckey:
            findings.append({"template_id": tid, "code": "PSH-001", "severity": "high", "message": "Replaceable notification lacks collapse_key."})
        elif ckey.lower() in _GENERIC_KEYS:
            findings.append({"template_id": tid, "code": "PSH-002", "severity": "warning", "message": f"Generic collapse_key '{ckey}' may over-merge unrelated alerts."})
        if ttl_s > max_ttl_s:
            findings.append({"template_id": tid, "code": "PSH-003", "severity": "warning", "message": f"ttl_s {ttl_s} exceeds cap {max_ttl_s}s."})
        if ttl_s < 0:
            findings.append({"template_id": tid, "code": "PSH-004", "severity": "high", "message": "ttl_s cannot be negative."})

    high = sum(1 for f in findings if f["severity"] == "high")
    warn = sum(1 for f in findings if f["severity"] == "warning")
    status = "fail" if high > 0 else ("warn" if warn > 0 else "pass")
    return {
        "plugin_id": PLUGIN_ID,
        "template_count": len(templates),
        "status": status,
        "high_count": high,
        "warning_count": warn,
        "findings": findings,
    }


def compute_fanout_savings(
    devices: list[dict[str, Any]],
    events: list[dict[str, Any]],
    max_inactive_min: float = 120.0,
) -> dict[str, Any]:
    """Compare broadcast-all vs deduped fan-out vs active-device-only strategies."""
    naive = len(devices) * len(events)
    dedup = simulate_push_fanout(devices, events, active_only=False, max_inactive_min=max_inactive_min)
    active = simulate_push_fanout(devices, events, active_only=True, max_inactive_min=max_inactive_min)
    return {
        "plugin_id": PLUGIN_ID,
        "naive_broadcast_count": naive,
        "dedup_delivered_count": dedup["delivered_count"],
        "dedup_reduction_pct": dedup["reduction_pct"],
        "active_only_delivered_count": active["delivered_count"],
        "active_only_reduction_pct": active["reduction_pct"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for mobile-push-dedup."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "simulate_push_fanout":
        return simulate_push_fanout(**args)
    if name == "audit_collapse_keys":
        return audit_collapse_keys(**args)
    if name == "rank_active_devices":
        return rank_active_devices(**args)
    if name == "compute_fanout_savings":
        return compute_fanout_savings(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Cross-device push collapse and dedup simulator.")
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
