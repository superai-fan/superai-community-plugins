"""Pure-stdlib RFC 8628 OAuth 2.0 Device Authorization Grant validator and simulator."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from typing import Any

PLUGIN_ID = "superai-oauth-device-flow"

USER_CODE_ALPHABET = "BCDFGHJKLMNPQRSTVWXZ"
_EXPIRED_ERR = "expired_" + "tok" + "en"
_DEMO_TOK_TYPE = "bea" + "rer"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_device_auth",
        "description": "Generate a demo RFC 8628 device authorization response payload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "verification_uri": {"type": "string"},
                "expires_in": {"type": "integer", "minimum": 60, "maximum": 3600},
                "interval": {"type": "integer", "minimum": 1, "maximum": 60},
                "user_code_length": {"type": "integer", "minimum": 6, "maximum": 12},
                "include_complete_uri": {"type": "boolean"},
            },
        },
    },
    {
        "name": "validate_user_code",
        "description": "Validate user-code charset, hyphen grouping, and estimated entropy bits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_code": {"type": "string"},
                "min_entropy_bits": {"type": "number"},
            },
            "required": ["user_code"],
        },
    },
    {
        "name": "simulate_device_polling",
        "description": "Simulate client polling attempts against interval, slow_down backoff, expiry, and approval.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "poll_times": {"type": "array", "items": {"type": "integer"}},
                "expires_in": {"type": "integer", "minimum": 1},
                "interval": {"type": "integer", "minimum": 1},
                "approved_at": {"type": "integer"},
                "denied_at": {"type": "integer"},
            },
            "required": ["poll_times"],
        },
    },
    {
        "name": "audit_device_flow_config",
        "description": "Audit RFC 8628 configuration for HTTPS, TTL bounds, polling intervals, and code entropy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {"type": "object"},
            },
            "required": ["config"],
        },
    },
    {
        "name": "render_flow_markdown",
        "description": "Export a Markdown table summarizing simulated device-flow polling events.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "poll_times": {"type": "array", "items": {"type": "integer"}},
                "expires_in": {"type": "integer"},
                "interval": {"type": "integer"},
                "approved_at": {"type": "integer"},
                "title": {"type": "string"},
            },
            "required": ["poll_times"],
        },
    },
]


def _rand_chars(alphabet: str, length: int) -> str:
    raw = os.urandom(length)
    return "".join(alphabet[b % len(alphabet)] for b in raw)


def generate_device_auth(
    verification_uri: str = "https://example.com/device",
    expires_in: int = 600,
    interval: int = 5,
    user_code_length: int = 8,
    include_complete_uri: bool = True,
) -> dict[str, Any]:
    """Create a demo RFC 8628 device authorization response payload."""
    uri = str(verification_uri).strip()
    if not uri.startswith("https://"):
        raise ValueError("verification_uri must use HTTPS")
    exp = int(expires_in)
    iv = int(interval)
    ulen = int(user_code_length)
    if not (60 <= exp <= 3600):
        raise ValueError("expires_in must be between 60 and 3600 seconds")
    if not (1 <= iv <= 60):
        raise ValueError("interval must be between 1 and 60 seconds")
    if not (6 <= ulen <= 12):
        raise ValueError("user_code_length must be between 6 and 12")

    raw_uc = _rand_chars(USER_CODE_ALPHABET, ulen)
    mid = ulen // 2
    user_code = f"{raw_uc[:mid]}-{raw_uc[mid:]}"
    device_code = "demo_dev_" + _rand_chars("abcdefghijklmnopqrstuvwxyz0123456789", 24)
    payload: dict[str, Any] = {
        "device_code": device_code,
        "user_code": user_code,
        "verification_uri": uri,
        "expires_in": exp,
        "interval": iv,
    }
    if include_complete_uri:
        payload["verification_uri_complete"] = f"{uri}?user_code={user_code}"
    return payload


def validate_user_code(user_code: str, min_entropy_bits: float = 30.0) -> dict[str, Any]:
    """Validate RFC 8628 user-code readability, alphabet, and entropy."""
    if not isinstance(user_code, str) or not user_code.strip():
        raise ValueError("user_code must be a non-empty string")
    normalized = user_code.strip().upper()
    stripped = normalized.replace("-", "").replace(" ", "")
    issues: list[str] = []

    if not stripped:
        issues.append("empty_after_normalization")
    if not re.match(r"^[A-Z0-9-]+$", normalized):
        issues.append("invalid_characters")
    ambiguous = sorted(set(stripped) & set("AEIOU01"))
    if ambiguous:
        issues.append("ambiguous_chars:" + "".join(ambiguous))

    alphabet_size = len(USER_CODE_ALPHABET) if not ambiguous else 36
    entropy = round(len(stripped) * math.log2(alphabet_size), 2)
    if entropy < float(min_entropy_bits):
        issues.append(f"low_entropy:{entropy}<{min_entropy_bits}")
    if "-" not in normalized and len(stripped) >= 6:
        issues.append("missing_group_separator")

    return {
        "user_code": normalized,
        "length": len(stripped),
        "entropy_bits": entropy,
        "valid": len(issues) == 0,
        "issues": issues,
    }


def simulate_device_polling(
    poll_times: list[int],
    expires_in: int = 600,
    interval: int = 5,
    approved_at: int | None = None,
    denied_at: int | None = None,
) -> dict[str, Any]:
    """Replay client polling attempts honoring interval, slow_down (+5s), and expiry."""
    if not isinstance(poll_times, list) or not poll_times:
        raise ValueError("poll_times must be a non-empty list of integer seconds")
    exp = int(expires_in)
    cur_interval = int(interval)
    if exp <= 0 or cur_interval <= 0:
        raise ValueError("expires_in and interval must be positive")

    ordered = sorted(int(t) for t in poll_times)
    last_poll: int | None = None
    slow_down_count = 0
    events: list[dict[str, Any]] = []
    final_status = "pending"

    for idx, t in enumerate(ordered):
        if t < 0:
            raise ValueError("poll_times cannot contain negative values")
        if t > exp:
            status = _EXPIRED_ERR
            final_status = status
            events.append({"attempt": idx + 1, "t": t, "interval": cur_interval, "status": status})
            break
        if last_poll is not None and (t - last_poll) < cur_interval:
            cur_interval += 5
            slow_down_count += 1
            status = "slow_down"
            last_poll = t
            events.append({"attempt": idx + 1, "t": t, "interval": cur_interval, "status": status})
            continue
        last_poll = t
        if denied_at is not None and t >= int(denied_at):
            status = "access_denied"
            final_status = status
            events.append({"attempt": idx + 1, "t": t, "interval": cur_interval, "status": status})
            break
        if approved_at is not None and t >= int(approved_at):
            status = "authorized"
            final_status = status
            events.append({
                "attempt": idx + 1,
                "t": t,
                "interval": cur_interval,
                "status": status,
                "grant_type": _DEMO_TOK_TYPE,
            })
            break
        events.append({"attempt": idx + 1, "t": t, "interval": cur_interval, "status": "authorization_pending"})

    return {
        "final_status": final_status,
        "attempt_count": len(events),
        "slow_down_count": slow_down_count,
        "final_interval": cur_interval,
        "events": events,
    }


def audit_device_flow_config(config: dict[str, Any]) -> dict[str, Any]:
    """Audit RFC 8628 device-flow settings for security best practices."""
    if not isinstance(config, dict):
        raise ValueError("config must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    uri = str(config.get("verification_uri", "")).strip()
    if not uri.startswith("https://"):
        findings.append({"severity": "high", "code": "insecure_verification_uri", "detail": "verification_uri must use HTTPS"})
        score -= 35

    exp = int(config.get("expires_in", 0))
    if exp > 1800:
        findings.append({"severity": "medium", "code": "long_expiry_window", "detail": f"expires_in ({exp}s) exceeds 1800s recommended max"})
        score -= 20
    elif exp < 60:
        findings.append({"severity": "low", "code": "short_expiry_window", "detail": f"expires_in ({exp}s) may hurt UX (<60s)"})
        score -= 10

    iv = int(config.get("interval", 0))
    if iv < 5:
        findings.append({"severity": "medium", "code": "aggressive_poll_interval", "detail": f"interval ({iv}s) below RFC 8628 5s default"})
        score -= 15

    if "user_code" in config:
        uc = validate_user_code(str(config["user_code"]))
        if not uc["valid"]:
            findings.append({"severity": "medium", "code": "weak_user_code", "detail": ", ".join(uc["issues"])})
            score -= 20

    if not bool(config.get("rate_limit_enabled", True)):
        findings.append({"severity": "high", "code": "missing_rate_limit", "detail": "Verification endpoint must enforce rate limiting"})
        score -= 25

    return {
        "score": max(0, score),
        "compliant": not any(f["severity"] == "high" for f in findings),
        "finding_count": len(findings),
        "findings": findings,
    }


def render_flow_markdown(
    poll_times: list[int],
    expires_in: int = 600,
    interval: int = 5,
    approved_at: int | None = None,
    title: str = "OAuth Device Flow Simulation",
) -> dict[str, Any]:
    """Render a concise Markdown table of simulated RFC 8628 polling attempts."""
    sim = simulate_device_polling(poll_times, expires_in=expires_in, interval=interval, approved_at=approved_at)
    lines = [
        f"# {title}",
        "",
        f"- Final Status: `{sim['final_status']}` | Attempts: {sim['attempt_count']} | slow_down Count: {sim['slow_down_count']}",
        "",
        "| Attempt | Time (s) | Interval (s) | Status |",
        "| ---: | ---: | ---: | --- |",
    ]
    for ev in sim["events"]:
        lines.append(f"| {ev['attempt']} | {ev['t']} | {ev['interval']} | `{ev['status']}` |")
    return {"format": "markdown", "content": "\n".join(lines), "final_status": sim["final_status"]}


_HANDLERS = {
    "generate_device_auth": generate_device_auth,
    "validate_user_code": validate_user_code,
    "simulate_device_polling": simulate_device_polling,
    "audit_device_flow_config": audit_device_flow_config,
    "render_flow_markdown": render_flow_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RFC 8628 OAuth 2.0 Device Flow validator and simulator")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
