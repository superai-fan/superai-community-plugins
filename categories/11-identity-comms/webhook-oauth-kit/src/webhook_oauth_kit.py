"""Pure-stdlib webhook subscription lifecycle and challenge-handshake validator."""

from __future__ import annotations

import argparse
import hmac
import json
import sys
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

PLUGIN_ID = "superai-webhook-oauth-kit"

STATES = ("draft", "pending_challenge", "active", "paused", "degraded", "expired_auth", "disabled", "deleted")
_TRANSITIONS: dict[tuple[str, str], str] = {
    ("draft", "register"): "pending_challenge",
    ("draft", "delete"): "deleted",
    ("pending_challenge", "challenge_verified"): "active",
    ("pending_challenge", "challenge_failed"): "disabled",
    ("pending_challenge", "challenge_timeout"): "disabled",
    ("pending_challenge", "delete"): "deleted",
    ("active", "pause"): "paused",
    ("active", "delivery_failures"): "degraded",
    ("active", "auth_expired"): "expired_auth",
    ("active", "disable"): "disabled",
    ("active", "delete"): "deleted",
    ("paused", "resume"): "active",
    ("paused", "disable"): "disabled",
    ("paused", "delete"): "deleted",
    ("degraded", "recovered"): "active",
    ("degraded", "auth_expired"): "expired_auth",
    ("degraded", "threshold_exceeded"): "disabled",
    ("degraded", "delete"): "deleted",
    ("expired_auth", "auth_refreshed"): "active",
    ("expired_auth", "disable"): "disabled",
    ("expired_auth", "delete"): "deleted",
    ("disabled", "resubscribe"): "pending_challenge",
    ("disabled", "delete"): "deleted",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_subscription_transition",
        "description": "Validate a webhook subscription lifecycle state-machine transition.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_state": {"type": "string", "enum": list(STATES)},
                "event": {"type": "string"},
            },
            "required": ["current_state", "event"],
        },
    },
    {
        "name": "verify_challenge_handshake",
        "description": "Verify an echoed challenge string in constant time with optional TTL expiry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expected_challenge": {"type": "string"},
                "received_challenge": {"type": "string"},
                "issued_ts": {"type": "integer"},
                "now_ts": {"type": "integer"},
                "max_age_seconds": {"type": "integer"},
            },
            "required": ["expected_challenge", "received_challenge"],
        },
    },
    {
        "name": "audit_oauth_window",
        "description": "Evaluate OAuth access expiry and proactive refresh window health.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expires_at": {"type": "string"},
                "now_iso": {"type": "string"},
                "refresh_lead_seconds": {"type": "integer"},
                "has_refresh_grant": {"type": "boolean"},
            },
            "required": ["expires_at"],
        },
    },
    {
        "name": "audit_subscription_record",
        "description": "Audit webhook subscription HTTPS URL, events, state, failures, and auth window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription": {"type": "object"},
                "now_iso": {"type": "string"},
            },
            "required": ["subscription"],
        },
    },
    {
        "name": "generate_resubscribe_checklist",
        "description": "Generate a prioritized Markdown recovery and resubscribe checklist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscription": {"type": "object"},
                "now_iso": {"type": "string"},
            },
            "required": ["subscription"],
        },
    },
]


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def validate_subscription_transition(current_state: str, event: str) -> dict[str, Any]:
    """Validate whether (current_state, event) is an allowed lifecycle transition."""
    cur = str(current_state or "").strip().lower()
    ev = str(event or "").strip().lower()
    if cur not in STATES:
        raise ValueError(f"Unknown subscription state '{current_state}'; expected one of {STATES}")
    nxt = _TRANSITIONS.get((cur, ev))
    allowed_events = sorted(e for (s, e) in _TRANSITIONS if s == cur)
    return {
        "valid": nxt is not None,
        "current_state": cur,
        "event": ev,
        "next_state": nxt,
        "allowed_events": allowed_events,
    }


def verify_challenge_handshake(
    expected_challenge: str,
    received_challenge: str,
    issued_ts: int | None = None,
    now_ts: int | None = None,
    max_age_seconds: int = 300,
) -> dict[str, Any]:
    """Verify echoed challenge value in constant time with optional TTL bound."""
    if not isinstance(expected_challenge, str) or not expected_challenge:
        raise ValueError("expected_challenge must be a non-empty string")
    if not isinstance(received_challenge, str):
        raise ValueError("received_challenge must be a string")

    age: int | None = None
    if issued_ts is not None:
        now = int(time.time()) if now_ts is None else int(now_ts)
        age = now - int(issued_ts)
        if age < 0:
            return {"verified": False, "reason": "issued_in_future", "age_seconds": age}
        if int(max_age_seconds) >= 0 and age > int(max_age_seconds):
            return {"verified": False, "reason": "challenge_expired", "age_seconds": age}

    matched = hmac.compare_digest(expected_challenge.encode("utf-8"), received_challenge.encode("utf-8"))
    return {
        "verified": matched,
        "reason": "ok" if matched else "challenge_mismatch",
        "age_seconds": age,
    }


def audit_oauth_window(
    expires_at: str,
    now_iso: str | None = None,
    refresh_lead_seconds: int = 600,
    has_refresh_grant: bool = True,
) -> dict[str, Any]:
    """Evaluate OAuth access expiry and refresh-window health."""
    exp_dt = _parse_iso(expires_at)
    now_dt = _parse_iso(now_iso) if now_iso else datetime.now(timezone.utc)
    remaining = (exp_dt - now_dt).total_seconds()
    issues: list[dict[str, str]] = []

    if remaining <= 0:
        status = "expired"
        issues.append({"severity": "critical", "code": "OAUTH_EXPIRED", "message": "Access window has expired"})
    elif remaining <= int(refresh_lead_seconds):
        status = "refresh_due"
        issues.append({"severity": "medium", "code": "OAUTH_REFRESH_DUE", "message": f"Only {remaining:.0f}s left before expiry"})
    else:
        status = "healthy"

    if not has_refresh_grant:
        issues.append({"severity": "high", "code": "NO_REFRESH_GRANT", "message": "No refresh grant available; manual re-consent required"})

    return {
        "status": status,
        "expires_at": exp_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "seconds_remaining": round(remaining, 1),
        "has_refresh_grant": bool(has_refresh_grant),
        "issues": issues,
    }


def audit_subscription_record(subscription: dict[str, Any], now_iso: str | None = None) -> dict[str, Any]:
    """Audit webhook subscription metadata for endpoint, state, failure, and auth health."""
    if not isinstance(subscription, dict):
        raise ValueError("subscription must be an object")
    sub_id = str(subscription.get("id", "sub-unknown"))
    state = str(subscription.get("state", "")).strip().lower()
    endpoint = str(subscription.get("endpoint_url", "")).strip()
    events = subscription.get("events", [])
    failures = int(subscription.get("consecutive_failures", 0))
    issues: list[dict[str, str]] = []

    if state not in STATES:
        issues.append({"severity": "critical", "code": "INVALID_STATE", "message": f"Unknown state '{state}'"})
    elif state in ("disabled", "expired_auth"):
        issues.append({"severity": "high", "code": "INACTIVE_STATE", "message": f"Subscription is currently '{state}'"})
    elif state in ("degraded", "pending_challenge"):
        issues.append({"severity": "medium", "code": "NON_STEADY_STATE", "message": f"Subscription requires attention in '{state}'"})

    parsed_url = urlparse(endpoint)
    if not endpoint or parsed_url.scheme not in ("https", "http") or not parsed_url.netloc:
        issues.append({"severity": "critical", "code": "INVALID_ENDPOINT", "message": f"Invalid endpoint_url: {endpoint!r}"})
    elif parsed_url.scheme != "https":
        issues.append({"severity": "high", "code": "INSECURE_ENDPOINT", "message": "Webhook endpoint should use HTTPS"})

    if not isinstance(events, list) or not events:
        issues.append({"severity": "high", "code": "EMPTY_EVENTS", "message": "Subscription must subscribe to at least one event"})

    if failures >= 10:
        issues.append({"severity": "high", "code": "HIGH_FAILURE_STREAK", "message": f"{failures} consecutive delivery failures"})
    elif failures >= 3:
        issues.append({"severity": "medium", "code": "ELEVATED_FAILURES", "message": f"{failures} consecutive delivery failures"})

    oauth_report: dict[str, Any] | None = None
    if subscription.get("oauth_expires_at"):
        oauth_report = audit_oauth_window(
            str(subscription["oauth_expires_at"]),
            now_iso=now_iso,
            has_refresh_grant=bool(subscription.get("has_refresh_grant", True)),
        )
        issues.extend(oauth_report["issues"])

    penalties = {"critical": 35, "high": 20, "medium": 10}
    score = max(0, 100 - sum(penalties.get(i["severity"], 0) for i in issues))
    sevs = {i["severity"] for i in issues}
    verdict = "fail" if ("critical" in sevs or "high" in sevs) else ("warn" if sevs else "pass")
    return {
        "id": sub_id,
        "state": state,
        "score": score,
        "verdict": verdict,
        "oauth": oauth_report,
        "issues": issues,
    }


def generate_resubscribe_checklist(subscription: dict[str, Any], now_iso: str | None = None) -> dict[str, Any]:
    """Generate a prioritized Markdown recovery/resubscribe checklist."""
    audit = audit_subscription_record(subscription, now_iso=now_iso)
    lines = [
        f"# Webhook Recovery Checklist: `{audit['id']}`",
        "",
        f"- State: `{audit['state']}` | Score: **{audit['score']}/100** | Verdict: `{audit['verdict']}`",
        "",
    ]
    if not audit["issues"]:
        lines.append("- [x] Subscription is healthy; no recovery action needed.")
    else:
        for iss in audit["issues"]:
            lines.append(f"- [ ] **[{iss['severity'].upper()}]** `{iss['code']}` — {iss['message']}")
        if audit["state"] == "disabled":
            lines.append("- [ ] Trigger `resubscribe` transition and complete verification challenge handshake.")
        if audit["state"] == "expired_auth":
            lines.append("- [ ] Renew OAuth authorization and trigger `auth_refreshed` transition.")
    return {"id": audit["id"], "verdict": audit["verdict"], "markdown": "\n".join(lines) + "\n"}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "validate_subscription_transition":
            res = validate_subscription_transition(args["current_state"], args["event"])
        elif tool_name == "verify_challenge_handshake":
            res = verify_challenge_handshake(
                args["expected_challenge"],
                args["received_challenge"],
                args.get("issued_ts"),
                args.get("now_ts"),
                int(args.get("max_age_seconds", 300)),
            )
        elif tool_name == "audit_oauth_window":
            res = audit_oauth_window(
                args["expires_at"],
                args.get("now_iso"),
                int(args.get("refresh_lead_seconds", 600)),
                bool(args.get("has_refresh_grant", True)),
            )
        elif tool_name == "audit_subscription_record":
            res = audit_subscription_record(args["subscription"], args.get("now_iso"))
        elif tool_name == "generate_resubscribe_checklist":
            res = generate_resubscribe_checklist(args["subscription"], args.get("now_iso"))
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Webhook subscription lifecycle validator")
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
