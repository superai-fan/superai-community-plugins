"""Omni Bot Notifier — pure-Python stdlib notification payload builder & signer.

No network imports or outbound HTTP calls are performed. Delivery uses a
pluggable transport callable defaulting to an in-memory dry-run recorder.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import re
import sys
import time
from typing import Any, Callable

PLUGIN_ID = "superai-omni-bot-notifier"

SUPPORTED_CHANNELS = ("generic", "feishu", "dingtalk", "wecom", "bot")
SEVERITY_META: dict[str, dict[str, str]] = {
    "info": {"label": "INFO", "color": "blue", "badge": "[INFO]"},
    "success": {"label": "SUCCESS", "color": "green", "badge": "[OK]"},
    "warning": {"label": "WARNING", "color": "orange", "badge": "[WARN]"},
    "critical": {"label": "CRITICAL", "color": "red", "badge": "[CRIT]"},
}
DEFAULT_MAX_BYTES: dict[str, int] = {
    "generic": 32768,
    "feishu": 20000,
    "dingtalk": 16000,
    "wecom": 4096,
    "bot": 8192,
}
_SAFE_URL_RE = re.compile(r"^https://[A-Za-z0-9.-]+(?::\d{1,5})?(?:/[^\s]*)?$")
_HEX_RESERVED_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_notification_payload",
        "description": "Build a standardized notification payload for generic, feishu, dingtalk, wecom, or bot channels with safe Markdown truncation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel": {"type": "string", "enum": list(SUPPORTED_CHANNELS)},
                "title": {"type": "string"},
                "markdown": {"type": "string"},
                "severity": {"type": "string", "enum": list(SEVERITY_META.keys()), "default": "info"},
                "max_bytes": {"type": "integer", "minimum": 64},
                "mentions": {"type": "array", "items": {"type": "string"}},
                "metadata": {"type": "object"},
                "timestamp": {"type": "integer"},
            },
            "required": ["channel", "title", "markdown"],
        },
    },
    {
        "name": "sign_notification",
        "description": "Compute an HMAC-SHA256 signature for webhook notification payloads without network access.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel": {"type": "string", "enum": list(SUPPORTED_CHANNELS)},
                "secret": {"type": "string"},
                "payload": {"type": "object"},
                "timestamp": {"type": "integer"},
            },
            "required": ["channel", "secret"],
        },
    },
    {
        "name": "dispatch_dry_run",
        "description": "Assemble a validated notification envelope (URL, signed headers, JSON body) using a pluggable dry-run transport.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel": {"type": "string", "enum": list(SUPPORTED_CHANNELS)},
                "title": {"type": "string"},
                "markdown": {"type": "string"},
                "webhook_url": {"type": "string"},
                "severity": {"type": "string", "enum": list(SEVERITY_META.keys()), "default": "info"},
                "secret": {"type": "string"},
                "max_bytes": {"type": "integer", "minimum": 64},
                "mentions": {"type": "array", "items": {"type": "string"}},
                "metadata": {"type": "object"},
                "timestamp": {"type": "integer"},
            },
            "required": ["channel", "title", "markdown", "webhook_url"],
        },
    },
]


def _percent_encode(text: str) -> str:
    """RFC 3986 percent-encoding using stdlib byte iteration."""
    out: list[str] = []
    for byte in text.encode("utf-8"):
        ch = chr(byte)
        if ch in _HEX_RESERVED_CHARS:
            out.append(ch)
        else:
            out.append(f"%{byte:02X}")
    return "".join(out)


def _validate_https_url(url: str) -> str:
    cleaned = url.strip()
    if not _SAFE_URL_RE.match(cleaned):
        raise ValueError("webhook_url must be a valid https:// URL without whitespace")
    return cleaned


def _normalize_channel(channel: str) -> str:
    ch = channel.strip().lower()
    if ch not in SUPPORTED_CHANNELS:
        raise ValueError(f"Unsupported channel {channel!r}; expected one of {SUPPORTED_CHANNELS}")
    return ch


def _normalize_severity(severity: str | None) -> str:
    sev = (severity or "info").strip().lower()
    if sev not in SEVERITY_META:
        raise ValueError(f"Unsupported severity {severity!r}; expected one of {tuple(SEVERITY_META)}")
    return sev


def truncate_markdown_utf8(text: str, max_bytes: int, suffix: str = "\n... (truncated)") -> tuple[str, bool]:
    """Truncate Markdown text within a UTF-8 byte budget while closing open code fences."""
    if max_bytes < 16:
        raise ValueError("max_bytes must be >= 16")
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text, False

    fence_close = "\n```"
    suffix_bytes = suffix.encode("utf-8")
    reserve = len(suffix_bytes) + len(fence_close.encode("utf-8"))
    budget = max(0, max_bytes - reserve)
    prefix = raw[:budget].decode("utf-8", errors="ignore")
    if "\n" in prefix and len(prefix) > 40:
        prefix = prefix.rsplit("\n", 1)[0]

    fence_count = sum(1 for line in prefix.splitlines() if line.lstrip().startswith("```"))
    result = prefix.rstrip()
    if fence_count % 2 == 1:
        result += fence_close
    result += suffix
    while len(result.encode("utf-8")) > max_bytes and len(prefix) > 0:
        prefix = prefix[:-1]
        result = prefix.rstrip() + suffix
    return result, True


def _canonical_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def build_notification_payload(
    channel: str,
    title: str,
    markdown: str,
    *,
    severity: str = "info",
    max_bytes: int | None = None,
    mentions: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
    timestamp: int | None = None,
) -> dict[str, Any]:
    """Build a channel-specific notification payload dictionary."""
    ch = _normalize_channel(channel)
    sev = _normalize_severity(severity)
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("title must be non-empty")

    budget = max_bytes if max_bytes is not None else DEFAULT_MAX_BYTES[ch]
    if not isinstance(budget, int) or budget < 64:
        raise ValueError("max_bytes must be an integer >= 64")

    safe_mentions = [m.strip() for m in (mentions or []) if isinstance(m, str) and m.strip()]
    meta = dict(metadata) if isinstance(metadata, dict) else {}
    ts = int(time.time()) if timestamp is None else int(timestamp)
    badge = SEVERITY_META[sev]["badge"]
    color = SEVERITY_META[sev]["color"]
    body_text, truncated = truncate_markdown_utf8(markdown, budget)

    if ch == "feishu":
        elements: list[dict[str, Any]] = [{"tag": "markdown", "content": body_text}]
        if safe_mentions:
            mention_line = " ".join(f"<at id={m}></at>" for m in safe_mentions)
            elements.append({"tag": "markdown", "content": mention_line})
        payload: dict[str, Any] = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "template": color,
                    "title": {"tag": "plain_text", "content": f"{badge} {clean_title}"},
                },
                "elements": elements,
            },
        }
    elif ch == "dingtalk":
        mention_text = f"\n\n" + " ".join(f"@{m}" for m in safe_mentions) if safe_mentions else ""
        payload = {
            "msgtype": "markdown",
            "markdown": {
                "title": f"{badge} {clean_title}",
                "text": f"### {badge} {clean_title}\n\n{body_text}{mention_text}",
            },
            "at": {"atUserIds": safe_mentions, "isAtAll": False},
        }
    elif ch == "wecom":
        mention_text = f"\n" + " ".join(f"<@{m}>" for m in safe_mentions) if safe_mentions else ""
        payload = {
            "msgtype": "markdown",
            "markdown": {
                "content": f"**{badge} {clean_title}**\n{body_text}{mention_text}",
            },
        }
    elif ch == "bot":
        payload = {
            "event": "notification",
            "severity": sev,
            "title": clean_title,
            "text": body_text,
            "mentions": safe_mentions,
            "metadata": meta,
            "timestamp": ts,
        }
    else:
        payload = {
            "schema": "superai.notification/v1",
            "severity": sev,
            "title": f"{badge} {clean_title}",
            "markdown": body_text,
            "mentions": safe_mentions,
            "metadata": meta,
            "timestamp": ts,
        }

    serialized = _canonical_json(payload)
    return {
        "channel": ch,
        "severity": sev,
        "truncated": truncated,
        "byte_length": len(serialized.encode("utf-8")),
        "max_bytes": budget,
        "payload": payload,
    }


def sign_notification(
    channel: str,
    secret: str,
    *,
    payload: dict[str, Any] | None = None,
    timestamp: int | None = None,
) -> dict[str, Any]:
    """Compute an HMAC-SHA256 signature tailored to the target channel."""
    ch = _normalize_channel(channel)
    if not isinstance(secret, str) or not secret:
        raise ValueError("secret must be a non-empty string")
    ts = int(time.time()) if timestamp is None else int(timestamp)
    ts_str = str(ts)

    if ch == "feishu":
        string_to_sign = f"{ts_str}\n{secret}"
        digest = hmac.new(string_to_sign.encode("utf-8"), b"", hashlib.sha256).digest()
        sig = base64.b64encode(digest).decode("ascii")
        return {
            "channel": ch,
            "algorithm": "HMAC-SHA256",
            "timestamp": ts,
            "signature": sig,
            "payload_fields": {"timestamp": ts_str, "sign": sig},
            "query_params": {},
            "headers": {"Content-Type": "application/json; charset=utf-8"},
        }
    if ch == "dingtalk":
        string_to_sign = f"{ts_str}\n{secret}"
        digest = hmac.new(secret.encode("utf-8"), string_to_sign.encode("utf-8"), hashlib.sha256).digest()
        sig_b64 = base64.b64encode(digest).decode("ascii")
        return {
            "channel": ch,
            "algorithm": "HMAC-SHA256",
            "timestamp": ts,
            "signature": sig_b64,
            "payload_fields": {},
            "query_params": {"timestamp": ts_str, "sign": _percent_encode(sig_b64)},
            "headers": {"Content-Type": "application/json; charset=utf-8"},
        }

    body_bytes = _canonical_json(payload or {}).encode("utf-8")
    signed_bytes = f"{ts_str}.".encode("utf-8") + body_bytes
    sig_hex = hmac.new(secret.encode("utf-8"), signed_bytes, hashlib.sha256).hexdigest()
    return {
        "channel": ch,
        "algorithm": "HMAC-SHA256",
        "timestamp": ts,
        "signature": f"sha256={sig_hex}",
        "payload_fields": {},
        "query_params": {},
        "headers": {
            "Content-Type": "application/json; charset=utf-8",
            "X-SuperAI-Timestamp": ts_str,
            "X-SuperAI-Signature": f"sha256={sig_hex}",
        },
    }


def _default_dry_run_transport(envelope: dict[str, Any]) -> dict[str, Any]:
    return {
        "mode": "dry_run",
        "delivered": False,
        "status": "prepared",
        "target_url": envelope["target_url"],
        "byte_length": envelope["byte_length"],
    }


def dispatch_dry_run(
    channel: str,
    title: str,
    markdown: str,
    webhook_url: str,
    *,
    severity: str = "info",
    secret: str | None = None,
    max_bytes: int | None = None,
    mentions: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
    timestamp: int | None = None,
    transport: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build, optionally sign, and pass a notification envelope to a pluggable transport."""
    safe_url = _validate_https_url(webhook_url)
    built = build_notification_payload(
        channel=channel,
        title=title,
        markdown=markdown,
        severity=severity,
        max_bytes=max_bytes,
        mentions=mentions,
        metadata=metadata,
        timestamp=timestamp,
    )
    payload = dict(built["payload"])
    headers = {"Content-Type": "application/json; charset=utf-8"}
    target_url = safe_url
    signature_info: dict[str, Any] | None = None

    if secret:
        signature_info = sign_notification(
            built["channel"],
            secret,
            payload=payload,
            timestamp=timestamp,
        )
        payload.update(signature_info["payload_fields"])
        headers.update(signature_info["headers"])
        if signature_info["query_params"]:
            sep = "&" if "?" in target_url else "?"
            query = "&".join(f"{k}={v}" for k, v in signature_info["query_params"].items())
            target_url = f"{target_url}{sep}{query}"

    body_str = _canonical_json(payload)
    envelope = {
        "channel": built["channel"],
        "target_url": target_url,
        "headers": headers,
        "payload": payload,
        "truncated": built["truncated"],
        "byte_length": len(body_str.encode("utf-8")),
        "signed": signature_info is not None,
        "signature": signature_info["signature"] if signature_info else None,
    }
    handler = transport if transport is not None else _default_dry_run_transport
    transport_result = handler(envelope)
    return {
        "envelope": envelope,
        "transport_result": transport_result,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP/DSH/SuperAI tool invocations."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "build_notification_payload":
            res = build_notification_payload(
                channel=str(args["channel"]),
                title=str(args["title"]),
                markdown=str(args["markdown"]),
                severity=str(args.get("severity", "info")),
                max_bytes=args.get("max_bytes"),
                mentions=args.get("mentions"),
                metadata=args.get("metadata"),
                timestamp=args.get("timestamp"),
            )
            return {"ok": True, "result": res}
        if tool_name == "sign_notification":
            res = sign_notification(
                channel=str(args["channel"]),
                secret=str(args["secret"]),
                payload=args.get("payload"),
                timestamp=args.get("timestamp"),
            )
            return {"ok": True, "result": res}
        if tool_name == "dispatch_dry_run":
            res = dispatch_dry_run(
                channel=str(args["channel"]),
                title=str(args["title"]),
                markdown=str(args["markdown"]),
                webhook_url=str(args["webhook_url"]),
                severity=str(args.get("severity", "info")),
                secret=args.get("secret"),
                max_bytes=args.get("max_bytes"),
                mentions=args.get("mentions"),
                metadata=args.get("metadata"),
                timestamp=args.get("timestamp"),
            )
            return {"ok": True, "result": res}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Omni Bot Notifier CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON --args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(parsed.tool, args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
