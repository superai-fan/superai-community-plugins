"""Opaque API credential slot pool rotator with cooldown quarantine and audit logging.

Handles strictly opaque slot IDs and masked hints only; never stores or handles real keys.
Pure Python 3.12 stdlib implementation.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-key-pool-rotator"
SLOT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$")
VALID_STRATEGIES = frozenset({"round_robin", "lru", "health"})
VALID_EVENTS = frozenset({"success", "rate_limited", "quota_exhausted", "auth_error", "transient_error"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "select_slot",
        "description": "Select the next available opaque credential slot using round_robin, lru, or health strategy.",
        "inputSchema": {
            "type": "object",
            "required": ["slots"],
            "properties": {
                "slots": {"type": "array", "items": {"type": "object"}},
                "strategy": {"type": "string", "enum": ["round_robin", "lru", "health"], "default": "round_robin"},
                "cursor": {"type": "integer", "minimum": 0, "default": 0},
                "now_ts": {"type": "number", "default": 0.0},
                "audit_log": {"type": "array", "items": {"type": "object"}},
                "max_audit_entries": {"type": "integer", "minimum": 1, "default": 100},
            },
        },
    },
    {
        "name": "record_slot_event",
        "description": "Record an outcome event for an opaque slot, updating cooldown quarantine, exhaustion state, and audit log.",
        "inputSchema": {
            "type": "object",
            "required": ["slots", "slot_id", "event"],
            "properties": {
                "slots": {"type": "array", "items": {"type": "object"}},
                "slot_id": {"type": "string"},
                "event": {"type": "string", "enum": ["success", "rate_limited", "quota_exhausted", "auth_error", "transient_error"]},
                "now_ts": {"type": "number", "default": 0.0},
                "cooldown_s": {"type": "number", "minimum": 0, "default": 60.0},
                "quota_reset_s": {"type": "number", "minimum": 0, "default": 3600.0},
                "audit_log": {"type": "array", "items": {"type": "object"}},
                "max_audit_entries": {"type": "integer", "minimum": 1, "default": 100},
                "reason": {"type": "string"},
            },
        },
    },
    {
        "name": "pool_status",
        "description": "Summarize slot availability, cooldown/exhausted counts, health scores, and recent audit log.",
        "inputSchema": {
            "type": "object",
            "required": ["slots"],
            "properties": {
                "slots": {"type": "array", "items": {"type": "object"}},
                "now_ts": {"type": "number", "default": 0.0},
                "audit_log": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _validate_slot_id(slot_id: Any) -> str:
    sid = str(slot_id or "").strip()
    if not SLOT_ID_RE.match(sid):
        raise ValueError(f"Invalid opaque slot_id {sid!r}: must match {SLOT_ID_RE.pattern}")
    return sid


def _validate_hint(hint: Any) -> str:
    text = str(hint or "").strip()
    if not text:
        return "****"
    if len(text) > 16 or "*" not in text:
        raise ValueError("Slot hint must be a short masked indicator containing '*' (max 16 chars)")
    return text


def _normalize_slots(slots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(slots, list) or not slots:
        raise ValueError("slots must be a non-empty list")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in slots:
        if not isinstance(raw, dict):
            raise ValueError("Each slot must be an object")
        sid = _validate_slot_id(raw.get("slot_id"))
        if sid in seen:
            raise ValueError(f"Duplicate slot_id: {sid!r}")
        seen.add(sid)
        normalized.append(
            {
                "slot_id": sid,
                "hint": _validate_hint(raw.get("hint")),
                "enabled": bool(raw.get("enabled", True)),
                "status": str(raw.get("status", "active")),
                "health_score": round(max(0.0, min(100.0, float(raw.get("health_score", 100.0)))), 2),
                "last_used_ts": float(raw.get("last_used_ts", 0.0)),
                "use_count": max(0, int(raw.get("use_count", 0))),
                "error_count": max(0, int(raw.get("error_count", 0))),
                "cooldown_until": float(raw.get("cooldown_until", 0.0)),
                "quota_reset_at": float(raw.get("quota_reset_at", 0.0)),
            }
        )
    return normalized


def _effective_status(slot: dict[str, Any], now_ts: float) -> str:
    if not slot["enabled"]:
        return "disabled"
    status = slot["status"]
    if status == "revoked":
        return "revoked"
    if status == "quota_exhausted":
        return "active" if now_ts >= slot["quota_reset_at"] else "quota_exhausted"
    if status == "cooldown":
        return "active" if now_ts >= slot["cooldown_until"] else "cooldown"
    return "active"


def _append_audit(
    audit_log: list[dict[str, Any]] | None,
    entry: dict[str, Any],
    max_entries: int = 100,
) -> list[dict[str, Any]]:
    log = [dict(e) for e in (audit_log or [])]
    log.append(entry)
    return log[-max(1, max_entries):]


def select_slot(
    slots: list[dict[str, Any]],
    *,
    strategy: str = "round_robin",
    cursor: int = 0,
    now_ts: float = 0.0,
    audit_log: list[dict[str, Any]] | None = None,
    max_audit_entries: int = 100,
) -> dict[str, Any]:
    """Select the next eligible opaque credential slot and return updated state."""
    if strategy not in VALID_STRATEGIES:
        raise ValueError(f"Unsupported strategy: {strategy!r}")
    if cursor < 0:
        raise ValueError("cursor must be >= 0")

    norm_slots = _normalize_slots(slots)
    eligible_idx: list[int] = []
    skipped: list[dict[str, str]] = []
    for idx, slot in enumerate(norm_slots):
        eff = _effective_status(slot, now_ts)
        slot["status"] = eff
        if eff == "active":
            eligible_idx.append(idx)
        else:
            skipped.append({"slot_id": slot["slot_id"], "reason": eff})

    if not eligible_idx:
        new_log = _append_audit(
            audit_log,
            {"ts": now_ts, "action": "select_failed", "strategy": strategy, "reason": "no_available_slots"},
            max_audit_entries,
        )
        return {
            "selected_slot": None,
            "hint": None,
            "strategy": strategy,
            "next_cursor": cursor,
            "skipped": skipped,
            "slots": norm_slots,
            "audit_log": new_log,
        }

    if strategy == "round_robin":
        chosen_idx = next((i for i in range(cursor % len(norm_slots), len(norm_slots)) if i in eligible_idx), eligible_idx[0])
        next_cursor = (chosen_idx + 1) % len(norm_slots)
    elif strategy == "lru":
        chosen_idx = min(eligible_idx, key=lambda i: (norm_slots[i]["last_used_ts"], norm_slots[i]["use_count"], i))
        next_cursor = cursor
    else:
        chosen_idx = max(eligible_idx, key=lambda i: (norm_slots[i]["health_score"], -norm_slots[i]["last_used_ts"], -i))
        next_cursor = cursor

    chosen = norm_slots[chosen_idx]
    chosen["last_used_ts"] = now_ts
    chosen["use_count"] += 1
    new_log = _append_audit(
        audit_log,
        {
            "ts": now_ts,
            "action": "slot_selected",
            "slot_id": chosen["slot_id"],
            "hint": chosen["hint"],
            "strategy": strategy,
        },
        max_audit_entries,
    )
    return {
        "selected_slot": chosen["slot_id"],
        "hint": chosen["hint"],
        "strategy": strategy,
        "next_cursor": next_cursor,
        "skipped": skipped,
        "slots": norm_slots,
        "audit_log": new_log,
    }


def record_slot_event(
    slots: list[dict[str, Any]],
    slot_id: str,
    event: str,
    *,
    now_ts: float = 0.0,
    cooldown_s: float = 60.0,
    quota_reset_s: float = 3600.0,
    audit_log: list[dict[str, Any]] | None = None,
    max_audit_entries: int = 100,
    reason: str | None = None,
) -> dict[str, Any]:
    """Apply an outcome event to a slot, updating quarantine/exhaustion and audit trail."""
    if event not in VALID_EVENTS:
        raise ValueError(f"Unsupported event: {event!r}")
    sid = _validate_slot_id(slot_id)
    norm_slots = _normalize_slots(slots)
    target = next((s for s in norm_slots if s["slot_id"] == sid), None)
    if target is None:
        raise ValueError(f"Slot not found: {sid!r}")

    prev_status = _effective_status(target, now_ts)
    if event == "success":
        target["status"] = "active"
        target["health_score"] = round(min(100.0, target["health_score"] + 10.0), 2)
        target["cooldown_until"] = 0.0
    elif event == "rate_limited":
        target["status"] = "cooldown"
        target["error_count"] += 1
        target["cooldown_until"] = now_ts + cooldown_s
        target["health_score"] = round(max(0.0, target["health_score"] - 15.0), 2)
    elif event == "transient_error":
        target["status"] = "cooldown"
        target["error_count"] += 1
        target["cooldown_until"] = now_ts + max(10.0, cooldown_s / 2.0)
        target["health_score"] = round(max(0.0, target["health_score"] - 20.0), 2)
    elif event == "quota_exhausted":
        target["status"] = "quota_exhausted"
        target["error_count"] += 1
        target["quota_reset_at"] = now_ts + quota_reset_s
        target["health_score"] = round(max(0.0, target["health_score"] - 25.0), 2)
    elif event == "auth_error":
        target["status"] = "revoked"
        target["error_count"] += 1
        target["health_score"] = 0.0

    new_log = _append_audit(
        audit_log,
        {
            "ts": now_ts,
            "action": "slot_event",
            "slot_id": sid,
            "event": event,
            "prev_status": prev_status,
            "new_status": target["status"],
            "reason": reason or event,
        },
        max_audit_entries,
    )
    return {"slot": target, "slots": norm_slots, "audit_log": new_log}


def pool_status(
    slots: list[dict[str, Any]],
    *,
    now_ts: float = 0.0,
    audit_log: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return summarized health and availability metrics for the credential slot pool."""
    norm_slots = _normalize_slots(slots)
    counts = {"active": 0, "cooldown": 0, "quota_exhausted": 0, "revoked": 0, "disabled": 0}
    view: list[dict[str, Any]] = []
    for slot in norm_slots:
        eff = _effective_status(slot, now_ts)
        counts[eff] = counts.get(eff, 0) + 1
        view.append(
            {
                "slot_id": slot["slot_id"],
                "hint": slot["hint"],
                "effective_status": eff,
                "health_score": slot["health_score"],
                "use_count": slot["use_count"],
                "error_count": slot["error_count"],
            }
        )
    return {
        "total_slots": len(norm_slots),
        "available_slots": counts["active"],
        "status_counts": counts,
        "slots": view,
        "recent_audit": list((audit_log or [])[-10:]),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH/SuperAI tool calls."""
    args = arguments or {}
    try:
        if not isinstance(args, dict):
            return {"ok": False, "error": "arguments must be an object"}
        if tool_name == "select_slot":
            return {
                "ok": True,
                "result": select_slot(
                    args["slots"],
                    strategy=str(args.get("strategy", "round_robin")),
                    cursor=int(args.get("cursor", 0)),
                    now_ts=float(args.get("now_ts", 0.0)),
                    audit_log=args.get("audit_log"),
                    max_audit_entries=int(args.get("max_audit_entries", 100)),
                ),
            }
        if tool_name == "record_slot_event":
            return {
                "ok": True,
                "result": record_slot_event(
                    args["slots"],
                    str(args["slot_id"]),
                    str(args["event"]),
                    now_ts=float(args.get("now_ts", 0.0)),
                    cooldown_s=float(args.get("cooldown_s", 60.0)),
                    quota_reset_s=float(args.get("quota_reset_s", 3600.0)),
                    audit_log=args.get("audit_log"),
                    max_audit_entries=int(args.get("max_audit_entries", 100)),
                    reason=args.get("reason"),
                ),
            }
        if tool_name == "pool_status":
            return {
                "ok": True,
                "result": pool_status(
                    args["slots"],
                    now_ts=float(args.get("now_ts", 0.0)),
                    audit_log=args.get("audit_log"),
                ),
            }
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Key Pool Rotator")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 2
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 2
    response = handle_tool(parsed.tool, args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
