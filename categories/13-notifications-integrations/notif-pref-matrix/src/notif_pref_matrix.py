"""User Notification Preference & Channel Matrix (superai-notif-pref-matrix).

Pure Python 3.12 standard-library engine evaluating per-event x per-channel
notification preferences, mandatory security overrides, quiet hours, digest
fallback routing, unsubscribe receipts, and cohort reach analytics.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-notif-pref-matrix"
VALID_CHANNELS = ("email", "push", "in_app", "digest", "pager")
MANDATORY_EVENTS = frozenset({"security_alert", "account_recovery", "legal_notice", "billing_receipt"})

DEFAULT_EVENT_CHANNELS: dict[str, list[str]] = {
    "security_alert": ["email", "push"],
    "account_recovery": ["email"],
    "legal_notice": ["email"],
    "billing_receipt": ["email"],
    "incident_update": ["email", "in_app", "push"],
    "comment_mention": ["in_app", "digest"],
    "product_digest": ["email"],
    "marketing": ["email"],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "resolve_delivery_channels",
        "description": "Resolve effective delivery channels for an event honoring user preferences, mandatory overrides, quiet hours, and digest fallback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_type": {"type": "string"},
                "preferences": {"type": "object", "default": {}},
                "timestamp": {"type": "string", "default": "2026-06-30T12:00:00Z"},
                "mandatory_events": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["event_type"],
        },
    },
    {
        "name": "audit_preference_matrix",
        "description": "Validate a user notification preference matrix for unknown channels and attempted opt-outs on mandatory events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preferences": {"type": "object"},
                "mandatory_events": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["preferences"],
        },
    },
    {
        "name": "build_unsubscribe_receipt",
        "description": "Apply a global or per-event unsubscribe request while protecting mandatory events and returning an audit receipt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_id": {"type": "string"},
                "scope": {"type": "string", "default": "all"},
                "event_type": {"type": "string", "default": ""},
                "channel": {"type": "string", "default": "email"},
                "timestamp": {"type": "string", "default": "2026-06-30T12:00:00Z"},
            },
            "required": ["user_id"],
        },
    },
    {
        "name": "summarize_channel_reach",
        "description": "Measure immediate, digest-fallback, and suppressed reach counts across a user cohort for a given event.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_type": {"type": "string"},
                "cohort": {"type": "array", "items": {"type": "object"}},
                "timestamp": {"type": "string", "default": "2026-06-30T12:00:00Z"},
            },
            "required": ["event_type", "cohort"],
        },
    },
]


def _parse_iso_utc(raw: str) -> datetime:
    text = str(raw or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _is_quiet(hour: int, qh: list[int] | None) -> bool:
    if not qh or len(qh) != 2:
        return False
    s, e = int(qh[0]), int(qh[1])
    if s == e:
        return False
    if s < e:
        return s <= hour < e
    return hour >= s or hour < e


def resolve_delivery_channels(
    event_type: str,
    preferences: dict[str, Any] | None = None,
    timestamp: str = "2026-06-30T12:00:00Z",
    mandatory_events: list[str] | None = None,
) -> dict[str, Any]:
    """Resolve effective delivery channels for an event and user preferences."""
    ev = str(event_type or "").strip().lower()
    if not ev:
        raise ValueError("event_type must be non-empty")
    prefs = preferences if isinstance(preferences, dict) else {}
    dt = _parse_iso_utc(timestamp)
    mandatory = {str(x).strip().lower() for x in (mandatory_events if mandatory_events is not None else MANDATORY_EVENTS)}
    is_mandatory = ev in mandatory

    tz_off = float(prefs.get("tz_offset_hours", 0.0))
    local_dt = dt + timedelta(hours=tz_off)
    in_quiet = _is_quiet(local_dt.hour, prefs.get("quiet_hours"))
    global_unsub = bool(prefs.get("global_unsubscribe", False))
    digest_fallback = bool(prefs.get("digest_fallback", True))
    matrix = prefs.get("channels") if isinstance(prefs.get("channels"), dict) else {}
    ev_prefs = matrix.get(ev, {}) if isinstance(matrix.get(ev), dict) else {}

    reasons: list[str] = []
    if is_mandatory:
        channels = list(DEFAULT_EVENT_CHANNELS.get(ev, ["email"]))
        if global_unsub:
            reasons.append("mandatory_override_global_unsubscribe")
        if in_quiet:
            reasons.append("mandatory_bypass_quiet_hours")
        mode = "immediate_mandatory"
        return {
            "event_type": ev,
            "is_mandatory": True,
            "delivery_mode": mode,
            "effective_channels": channels,
            "suppressed_channels": [],
            "in_quiet_hours": in_quiet,
            "reasons": reasons or ["mandatory_policy"],
        }

    if global_unsub:
        return {
            "event_type": ev,
            "is_mandatory": False,
            "delivery_mode": "suppressed",
            "effective_channels": [],
            "suppressed_channels": list(DEFAULT_EVENT_CHANNELS.get(ev, ["email"])),
            "in_quiet_hours": in_quiet,
            "reasons": ["global_unsubscribe_active"],
        }

    base_channels = list(DEFAULT_EVENT_CHANNELS.get(ev, ["in_app"]))
    enabled: list[str] = []
    suppressed: list[str] = []

    all_candidates = list(dict.fromkeys(base_channels + [k for k in ev_prefs.keys() if k in VALID_CHANNELS]))
    for ch in all_candidates:
        if ch in ev_prefs:
            allowed = bool(ev_prefs[ch])
        else:
            allowed = ch in base_channels
        if allowed:
            enabled.append(ch)
        else:
            suppressed.append(ch)

    if in_quiet and enabled:
        intrusive = [ch for ch in enabled if ch in {"push", "pager"}]
        if intrusive:
            enabled = [ch for ch in enabled if ch not in {"push", "pager"}]
            suppressed.extend(intrusive)
            reasons.append(f"quiet_hours_suppressed:{','.join(intrusive)}")

    if not enabled:
        if digest_fallback and ev != "marketing":
            enabled = ["digest"]
            mode = "digest_fallback"
            reasons.append("fallback_to_digest")
        else:
            mode = "suppressed"
            reasons.append("no_enabled_channels")
    elif enabled == ["digest"]:
        mode = "digest_only"
    else:
        mode = "immediate"

    return {
        "event_type": ev,
        "is_mandatory": False,
        "delivery_mode": mode,
        "effective_channels": enabled,
        "suppressed_channels": sorted(set(suppressed)),
        "in_quiet_hours": in_quiet,
        "reasons": reasons or ["user_preference_applied"],
    }


def audit_preference_matrix(
    preferences: dict[str, Any],
    mandatory_events: list[str] | None = None,
) -> dict[str, Any]:
    """Audit a user preference matrix for invalid channels and mandatory opt-outs."""
    if not isinstance(preferences, dict):
        raise ValueError("preferences must be a JSON object")
    mandatory = {str(x).strip().lower() for x in (mandatory_events if mandatory_events is not None else MANDATORY_EVENTS)}
    matrix = preferences.get("channels") if isinstance(preferences.get("channels"), dict) else {}

    errors: list[str] = []
    warnings: list[str] = []

    if preferences.get("global_unsubscribe"):
        warnings.append("global_unsubscribe enabled; mandatory security/legal notices will still deliver")

    for ev_name, ch_map in matrix.items():
        ev = str(ev_name).strip().lower()
        if not isinstance(ch_map, dict):
            errors.append(f"channels[{ev}] must be an object")
            continue
        for ch_name, flag in ch_map.items():
            ch = str(ch_name).strip().lower()
            if ch not in VALID_CHANNELS:
                errors.append(f"channels[{ev}][{ch}] uses unsupported channel")
            if ev in mandatory and not bool(flag):
                warnings.append(f"cannot opt out of mandatory event {ev!r} channel {ch!r}; policy will override")

    qh = preferences.get("quiet_hours")
    if qh is not None:
        if not isinstance(qh, list) or len(qh) != 2 or not all(0 <= int(h) <= 23 for h in qh):
            errors.append("quiet_hours must be a 2-element list of hours in 0..23")

    return {
        "valid": len(errors) == 0,
        "event_entries": len(matrix),
        "errors": errors,
        "warnings": warnings,
    }


def build_unsubscribe_receipt(
    user_id: str,
    scope: str = "all",
    event_type: str = "",
    channel: str = "email",
    timestamp: str = "2026-06-30T12:00:00Z",
) -> dict[str, Any]:
    """Process an unsubscribe request and return a compliance receipt."""
    uid = str(user_id).strip()
    if not uid:
        raise ValueError("user_id must be non-empty")
    dt = _parse_iso_utc(timestamp)
    scope_key = str(scope).strip().lower()
    ev = str(event_type or "").strip().lower()
    ch = str(channel or "email").strip().lower()

    if scope_key not in {"all", "event", "channel"}:
        raise ValueError(f"Unsupported scope: {scope!r}; expected all, event, or channel")
    if ch not in VALID_CHANNELS:
        raise ValueError(f"Unsupported channel: {channel!r}")
    if scope_key == "event" and ev in MANDATORY_EVENTS:
        return {
            "user_id": uid,
            "accepted": False,
            "reason": f"mandatory_event_locked:{ev}",
            "effective_at": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "undo_token": "",
        }

    seed = f"{uid}|{scope_key}|{ev}|{ch}|{dt.strftime('%Y-%m-%dT%H:%M:%SZ')}"
    token = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]
    return {
        "user_id": uid,
        "accepted": True,
        "scope": scope_key,
        "event_type": ev or "*",
        "channel": ch,
        "mandatory_still_enabled": sorted(MANDATORY_EVENTS),
        "effective_at": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "undo_token": token,
    }


def summarize_channel_reach(
    event_type: str,
    cohort: list[dict[str, Any]],
    timestamp: str = "2026-06-30T12:00:00Z",
) -> dict[str, Any]:
    """Summarize immediate, digest, and suppressed reach across a user cohort."""
    if not isinstance(cohort, list):
        raise ValueError("cohort must be a list")

    mode_counts = {"immediate_mandatory": 0, "immediate": 0, "digest_only": 0, "digest_fallback": 0, "suppressed": 0}
    channel_counts: dict[str, int] = {}

    for entry in cohort:
        prefs = entry.get("preferences", entry) if isinstance(entry, dict) else {}
        res = resolve_delivery_channels(event_type, preferences=prefs, timestamp=timestamp)
        mode = res["delivery_mode"]
        mode_counts[mode] = mode_counts.get(mode, 0) + 1
        for ch in res["effective_channels"]:
            channel_counts[ch] = channel_counts.get(ch, 0) + 1

    total = len(cohort)
    reachable = total - mode_counts["suppressed"]
    return {
        "event_type": event_type,
        "cohort_size": total,
        "reachable_count": reachable,
        "reach_rate_pct": round((reachable / total * 100.0) if total else 0.0, 2),
        "suppression_rate_pct": round((mode_counts["suppressed"] / total * 100.0) if total else 0.0, 2),
        "mode_counts": mode_counts,
        "channel_counts": channel_counts,
    }


TOOL_HANDLERS = {
    "resolve_delivery_channels": resolve_delivery_channels,
    "audit_preference_matrix": audit_preference_matrix,
    "build_unsubscribe_receipt": build_unsubscribe_receipt,
    "summarize_channel_reach": summarize_channel_reach,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="User Notification Preference & Channel Matrix CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
