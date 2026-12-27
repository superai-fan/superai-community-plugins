"""Chat Bot Payload & Rate-Limit Linter (superai-chat-webhook-lint).

Pure Python 3.12 standard-library validator checking IM bot webhook payloads
against byte/character/button quotas, mention-storm abuse, rate-limit bursts,
and UTF-8 byte-safe message splitting.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-chat-webhook-lint"

PROFILE_LIMITS: dict[str, dict[str, int]] = {
    "feishu_bot": {"max_bytes": 30720, "max_chars": 8000, "max_buttons": 4, "max_fields": 8, "rpm": 20, "rps": 5},
    "dingtalk_bot": {"max_bytes": 20000, "max_chars": 5000, "max_buttons": 4, "max_fields": 8, "rpm": 20, "rps": 5},
    "teams_card": {"max_bytes": 28672, "max_chars": 6000, "max_buttons": 6, "max_fields": 10, "rpm": 30, "rps": 4},
    "generic_markdown": {"max_bytes": 16384, "max_chars": 4000, "max_buttons": 5, "max_fields": 10, "rpm": 30, "rps": 5},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_bot_payload",
        "description": "Validate IM bot markdown or card payload against platform byte, character, button, field, and URL limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "enum": list(PROFILE_LIMITS.keys()), "default": "generic_markdown"},
                "text": {"type": "string", "default": ""},
                "buttons": {"type": "array", "items": {"type": "object"}, "default": []},
                "fields": {"type": "array", "items": {"type": "object"}, "default": []},
            },
        },
    },
    {
        "name": "detect_mention_storm",
        "description": "Detect broadcast/excessive mentions (@all, @here, @channel, @user) and return neutralized safe text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "max_user_mentions": {"type": "integer", "minimum": 0, "default": 5},
                "allow_broadcast": {"type": "boolean", "default": False},
            },
            "required": ["text"],
        },
    },
    {
        "name": "simulate_rate_quota",
        "description": "Simulate burst webhook deliveries against profile per-minute and per-second rate limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "enum": list(PROFILE_LIMITS.keys()), "default": "feishu_bot"},
                "message_timestamps_sec": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["message_timestamps_sec"],
        },
    },
    {
        "name": "split_bot_message",
        "description": "Split oversized IM markdown text cleanly within UTF-8 byte limits and line boundaries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "profile": {"type": "string", "enum": list(PROFILE_LIMITS.keys()), "default": "generic_markdown"},
                "max_bytes": {"type": "integer", "minimum": 64},
            },
            "required": ["text"],
        },
    },
]


def detect_mention_storm(
    text: str,
    max_user_mentions: int = 5,
    allow_broadcast: bool = False,
) -> dict[str, Any]:
    """Detect excessive broadcast or user mentions and offer sanitized text."""
    body = str(text or "")
    cap = int(max_user_mentions)
    if cap < 0:
        raise ValueError("max_user_mentions must be non-negative")

    broadcast_hits = re.findall(r"(?i)@(all|here|channel|everyone)\b", body)
    all_mentions = re.findall(r"@[A-Za-z0-9_.-]+", body)
    broadcast_lower = {"all", "here", "channel", "everyone"}
    user_mentions = [m for m in all_mentions if m[1:].lower() not in broadcast_lower]

    issues: list[str] = []
    if broadcast_hits and not allow_broadcast:
        issues.append(f"broadcast mention(s) disallowed: {sorted({h.lower() for h in broadcast_hits})}")
    if len(user_mentions) > cap:
        issues.append(f"user mention count ({len(user_mentions)}) exceeds cap ({cap})")

    sanitized = body
    if not allow_broadcast:
        sanitized = re.sub(r"(?i)@(all|here|channel|everyone)\b", lambda m: f"[at-{m.group(1).lower()}]", sanitized)

    return {
        "storm_detected": len(issues) > 0,
        "broadcast_mention_count": len(broadcast_hits),
        "user_mention_count": len(user_mentions),
        "max_user_mentions": cap,
        "issues": issues,
        "sanitized_text": sanitized,
    }


def lint_bot_payload(
    profile: str = "generic_markdown",
    text: str = "",
    buttons: list[dict[str, Any]] | None = None,
    fields: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate an IM bot payload against profile byte/char/element/URL rules."""
    prof = str(profile).strip().lower()
    if prof not in PROFILE_LIMITS:
        raise ValueError(f"Unsupported profile: {profile!r}. Expected one of {sorted(PROFILE_LIMITS)}")
    limits = PROFILE_LIMITS[prof]
    body = str(text or "")
    btn_list = buttons or []
    fld_list = fields or []

    byte_size = len(body.encode("utf-8"))
    char_count = len(body)
    errors: list[str] = []
    warnings: list[str] = []

    if byte_size > limits["max_bytes"]:
        errors.append(f"UTF-8 byte size ({byte_size}) exceeds {prof} limit ({limits['max_bytes']})")
    elif byte_size > int(limits["max_bytes"] * 0.85):
        warnings.append(f"UTF-8 byte size ({byte_size}) is above 85% of {prof} limit")

    if char_count > limits["max_chars"]:
        errors.append(f"character count ({char_count}) exceeds {prof} limit ({limits['max_chars']})")
    if len(btn_list) > limits["max_buttons"]:
        errors.append(f"button count ({len(btn_list)}) exceeds {prof} limit ({limits['max_buttons']})")
    if len(fld_list) > limits["max_fields"]:
        errors.append(f"field count ({len(fld_list)}) exceeds {prof} limit ({limits['max_fields']})")

    for idx, btn in enumerate(btn_list):
        if not isinstance(btn, dict):
            errors.append(f"buttons[{idx}] must be an object")
            continue
        url = str(btn.get("url", "")).strip()
        if not (url.lower().startswith("https://") or url.lower().startswith("http://")):
            errors.append(f"buttons[{idx}].url has unsafe scheme: {url!r}")
        if not str(btn.get("label", btn.get("title", ""))).strip():
            errors.append(f"buttons[{idx}] missing label")

    mentions = detect_mention_storm(body)
    if mentions["storm_detected"]:
        warnings.extend(mentions["issues"])

    return {
        "profile": prof,
        "valid": len(errors) == 0,
        "byte_size": byte_size,
        "char_count": char_count,
        "button_count": len(btn_list),
        "field_count": len(fld_list),
        "limits": dict(limits),
        "errors": errors,
        "warnings": warnings,
    }


def simulate_rate_quota(
    message_timestamps_sec: list[float],
    profile: str = "feishu_bot",
) -> dict[str, Any]:
    """Simulate burst webhook sends against profile RPS and RPM limits."""
    prof = str(profile).strip().lower()
    if prof not in PROFILE_LIMITS:
        raise ValueError(f"Unsupported profile: {profile!r}")
    if not isinstance(message_timestamps_sec, list):
        raise ValueError("message_timestamps_sec must be a list of numbers")

    limits = PROFILE_LIMITS[prof]
    rpm = limits["rpm"]
    rps = limits["rps"]
    ordered = sorted(float(t) for t in message_timestamps_sec)

    accepted_ts: list[float] = []
    throttled_count = 0
    decisions: list[dict[str, Any]] = []

    for ts in ordered:
        recent_sec = [t for t in accepted_ts if ts - t < 1.0]
        recent_min = [t for t in accepted_ts if ts - t < 60.0]
        if len(recent_sec) >= rps:
            throttled_count += 1
            decisions.append({"timestamp_sec": ts, "outcome": "throttled_rps"})
        elif len(recent_min) >= rpm:
            throttled_count += 1
            decisions.append({"timestamp_sec": ts, "outcome": "throttled_rpm"})
        else:
            accepted_ts.append(ts)
            decisions.append({"timestamp_sec": ts, "outcome": "accepted"})

    min_spacing = round(max(1.0 / rps, 60.0 / rpm), 2)
    return {
        "profile": prof,
        "rpm_limit": rpm,
        "rps_limit": rps,
        "total_messages": len(ordered),
        "accepted_count": len(accepted_ts),
        "throttled_count": throttled_count,
        "throttle_rate_pct": round((throttled_count / len(ordered) * 100.0) if ordered else 0.0, 2),
        "recommended_min_spacing_sec": min_spacing,
        "decisions": decisions,
    }


def split_bot_message(
    text: str,
    profile: str = "generic_markdown",
    max_bytes: int | None = None,
) -> dict[str, Any]:
    """Split oversized IM markdown text cleanly within UTF-8 byte limits."""
    prof = str(profile).strip().lower()
    if prof not in PROFILE_LIMITS:
        raise ValueError(f"Unsupported profile: {profile!r}")
    byte_cap = int(max_bytes) if max_bytes is not None else PROFILE_LIMITS[prof]["max_bytes"]
    if byte_cap < 64:
        raise ValueError("max_bytes must be >= 64")

    cleaned = str(text or "").strip()
    if not cleaned:
        return {"profile": prof, "max_bytes": byte_cap, "chunk_count": 0, "chunks": []}

    reserve = 16
    usable = max(32, byte_cap - reserve)
    if len(cleaned.encode("utf-8")) <= byte_cap:
        return {"profile": prof, "max_bytes": byte_cap, "chunk_count": 1, "chunks": [cleaned]}

    raw_chunks: list[str] = []
    buffer: list[str] = []
    buf_bytes = 0

    for line in cleaned.splitlines():
        line_bytes = len(line.encode("utf-8"))
        if line_bytes > usable:
            if buffer:
                raw_chunks.append("\n".join(buffer))
                buffer = []
                buf_bytes = 0
            cur = ""
            for ch in line:
                if len((cur + ch).encode("utf-8")) > usable:
                    raw_chunks.append(cur)
                    cur = ch
                else:
                    cur += ch
            if cur:
                buffer = [cur]
                buf_bytes = len(cur.encode("utf-8"))
            continue

        add_bytes = line_bytes + (1 if buffer else 0)
        if buffer and buf_bytes + add_bytes > usable:
            raw_chunks.append("\n".join(buffer))
            buffer = [line]
            buf_bytes = line_bytes
        else:
            buffer.append(line)
            buf_bytes += add_bytes

    if buffer:
        raw_chunks.append("\n".join(buffer))

    total = len(raw_chunks)
    final = [f"[{idx}/{total}]\n{part}" for idx, part in enumerate(raw_chunks, start=1)] if total > 1 else raw_chunks
    return {
        "profile": prof,
        "max_bytes": byte_cap,
        "chunk_count": len(final),
        "max_chunk_bytes": max(len(c.encode("utf-8")) for c in final),
        "chunks": final,
    }


TOOL_HANDLERS = {
    "lint_bot_payload": lint_bot_payload,
    "detect_mention_storm": detect_mention_storm,
    "simulate_rate_quota": simulate_rate_quota,
    "split_bot_message": split_bot_message,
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
    parser = argparse.ArgumentParser(description="Chat Bot Payload & Rate-Limit Linter CLI")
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
